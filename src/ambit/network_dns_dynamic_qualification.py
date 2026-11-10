"""Source-bound Linux engineering qualification for dynamic DNS attribution.

Real native capture is required. Portable tests of the decoder cannot qualify the
hooks. This runner creates only its own cgroups/children and never submits Slurm.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import select
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .controller_capture import _canonical, _credentials, _subject
from .controller_capture_linux import observe_controller_process
from .controller_capture_fault_controls import PinnedProcess, validate_collector, verify_pause_evidence
from .controller_capture_qualification import trusted_file
from .controller_process_capture import _manifest
from .network_dns_dynamic_capture import build_dynamic_dns_capture
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .schemas.network_sensor_records import (
    NetworkSensorContext, NetworkSensorScopeMatch, NetworkSensorScopeType, NetworkSensorStatus,
)
from .storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record

_OUTPUT = Path("/var/lib/ambit/qualification-evidence")
_CGROUP = Path("/sys/fs/cgroup/ambit-dynamic-dns-qualification")
CASES = ("dynamic-subjects", "duplicate-key", "wrong-peer", "pending-query", "reader-loss")
_FIELDS = {"schema_version", "qualification_id", "runtime", "runtime_sha256", "python_sha256",
    "collector", "collector_sha256", "bpf_object", "bpf_object_sha256", "execution_uid", "execution_gid", "cluster_name"}


def _configuration(value: object) -> dict:
    if (not isinstance(value, dict) or set(value) != _FIELDS
            or value["schema_version"] != "ambit.network-dns-dynamic-qualification-configuration/v0.2"
            or not isinstance(value["qualification_id"], str)
            or re.fullmatch(r"network-dns-dynamic-qualification-[A-Za-z0-9._-]{1,45}", value["qualification_id"]) is None
            or any(type(value[key]) is not int or not 1 <= value[key] < 2**32 for key in ("execution_uid", "execution_gid"))
            or not isinstance(value["cluster_name"], str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", value["cluster_name"]) is None):
        raise ValueError("dynamic DNS qualification configuration is invalid")
    for key in ("runtime", "collector", "bpf_object"):
        if not isinstance(value[key], str) or not Path(value[key]).is_absolute() or ".." in Path(value[key]).parts:
            raise ValueError("dynamic DNS qualification source path is invalid")
    for key in ("runtime_sha256", "collector_sha256", "bpf_object_sha256", "python_sha256"):
        if not isinstance(value[key], str) or re.fullmatch(r"[a-f0-9]{64}", value[key]) is None:
            raise ValueError("dynamic DNS qualification source digest is invalid")
    return value


def _sources(configuration: dict) -> None:
    require_pinned_runtime(Path(configuration["runtime"]), configuration["runtime_sha256"])
    for role, mode in (("runtime", 0o555), ("collector", 0o555), ("bpf_object", 0o444)):
        if hashlib.sha256(trusted_file(Path(configuration[role]), mode=mode)).hexdigest() != configuration[role + "_sha256"]:
            raise ValueError("dynamic DNS qualification source changed: " + role)
    if hashlib.sha256(trusted_file(Path("/usr/bin/python3.10"), mode=0o755)).hexdigest() != configuration["python_sha256"]:
        raise ValueError("dynamic DNS qualification interpreter changed")


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _query(index: int) -> bytes:
    labels = (f"child-{index}", "ambit", "test")
    name = b"".join(bytes((len(label),)) + label.encode("ascii") for label in labels) + b"\0"
    return b"\x12\x34\x01\0\0\1\0\0\0\0\0\0" + name + b"\0\1\0\1"


def _reply(packet: bytes) -> bytes:
    return packet[:2] + b"\x81\x80\0\1\0\1\0\0\0\0" + packet[12:] + b"\xc0\x0c\0\1\0\1\0\0\0\1\0\4\xc0\0\2\x0a"


def _worker(case: str, index: int, port: int) -> None:
    family = socket.AF_INET6 if index in (2, 3) else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as connection:
        connection.settimeout(2)
        server = ("::1", port) if family == socket.AF_INET6 else ("127.0.0.1", port)
        if index == 4:
            try:
                connection.sendto(_query(index), ("255.255.255.255", port))
            except OSError as exc:
                if exc.errno not in (1, 13):
                    raise
            else:
                raise ValueError("broadcast send unexpectedly succeeded without SO_BROADCAST")
        elif case in ("duplicate-key", "pending-query"):
            connection.sendto(_query(index), server)
            if case == "duplicate-key":
                connection.sendto(_query(index), server)
            time.sleep(0.1)
        else:
            for _ in range(5000 if case == "reader-loss" else 1):
                connection.sendto(_query(index), server)
                packet, _ = connection.recvfrom(2048)
                if packet != _reply(_query(index)):
                    raise ValueError("engineering DNS response disagrees")


def _server(sockets: tuple, stopped: threading.Event, respond: bool, wrong_peer: socket.socket | None = None) -> None:
    while not stopped.is_set():
        try:
            readable, _, _ = select.select(sockets, (), (), 0.05)
            for connection in readable:
                packet, peer = connection.recvfrom(2048)
                if respond:
                    (connection if wrong_peer is None else wrong_peer).sendto(_reply(packet), peer)
        except OSError:
            if not stopped.is_set():
                raise


def _case(configuration: dict, root: Path, case: str, cgroup: Path) -> None:
    directory = root / case
    directory.mkdir(mode=0o700)
    children, releases, ready_reads = [], [], []
    collector, reader_paused, pinned = None, False, None
    stopped = threading.Event()
    server_thread = None
    ipv4 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ipv6 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    wrong_peer = None
    ipv6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    try:
        ipv6.bind(("::1", 0))
        port = ipv6.getsockname()[1]
        ipv4.bind(("127.0.0.1", port))
        if case == "wrong-peer":
            wrong_peer = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            wrong_peer.bind(("127.0.0.2", port))
        cgroup.mkdir(mode=0o755)
        nested = cgroup / "nested"
        nested.mkdir(mode=0o755)
        parent_pid = os.getpid()
        libc = ctypes.CDLL(None, use_errno=True)
        for index in range(5 if case == "dynamic-subjects" else 1):
            read_release, write_release = os.pipe()
            read_ready, write_ready = os.pipe()
            pid = os.fork()
            if pid == 0:
                try:
                    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
                        os._exit(124)
                    os.close(write_release)
                    os.close(read_ready)
                    for inherited in releases + ready_reads:
                        os.close(inherited)
                    ipv4.close()
                    ipv6.close()
                    if wrong_peer is not None:
                        wrong_peer.close()
                    os.setgroups([])
                    os.setgid(configuration["execution_gid"])
                    os.setuid(configuration["execution_uid"])
                    # Credential changes clear PR_SET_PDEATHSIG on Linux.
                    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent_pid:
                        os._exit(124)
                    os.write(write_ready, b"1")
                    os.close(write_ready)
                    if os.read(read_release, 1) != b"1":
                        os._exit(125)
                    os.close(read_release)
                    _worker(case, index, port)
                    os._exit(0)
                except BaseException:
                    os._exit(126)
            os.close(read_release)
            os.close(write_ready)
            children.append(pid)
            releases.append(write_release)
            ready_reads.append(read_ready)
            target = nested if index in (2, 3) else cgroup
            (target / "cgroup.procs").write_text(str(pid) + "\n")
        subjects = []
        for index, (pid, ready) in enumerate(zip(children, ready_reads)):
            if not select.select((ready,), (), (), 5)[0] or os.read(ready, 2) != b"1":
                raise ValueError("DNS qualification child did not reach its blocked identity gate")
            observed = observe_controller_process(pid=pid)
            if observed.uid != configuration["execution_uid"] or _credentials(observed.proc_status, "Gid") != configuration["execution_gid"]:
                raise ValueError("DNS qualification child credentials disagree")
            subjects.append({"pid": pid, "worker_index": index, "process_start_ticks": observed.process_start_ticks, "cgroup_id": observed.cgroup_id,
                "source_host": observed.source_host, "boot_id": observed.boot_id, "observation": observed.document(),
                "network_namespace_inode": Path(f"/proc/{pid}/ns/net").stat().st_ino})
        server_thread = threading.Thread(target=_server, args=((ipv4, ipv6), stopped, case not in ("duplicate-key", "pending-query"), wrong_peer), daemon=True)
        server_thread.start()
        ready_read, ready_write = os.pipe()
        started = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        with (directory / "collector.stderr").open("xb", buffering=0) as stderr:
            os.chmod(directory / "collector.stderr", 0o400)
            try:
                collector = subprocess.Popen((configuration["collector"], configuration["bpf_object"], str(cgroup),
                    str(cgroup.stat().st_ino), "target-and-descendants", str(port), str(directory / "dns.raw"),
                    str(directory / "terminal.json"), str(ready_write)), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=stderr, pass_fds=(ready_write,), cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C"})
            finally:
                os.close(ready_write)
            try:
                if not select.select((ready_read,), (), (), 30)[0] or os.read(ready_read, 2) != b"1" or collector.poll() is not None:
                    raise ValueError("dynamic DNS collector readiness failed")
            finally:
                os.close(ready_read)
            ready_time = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            pinned = PinnedProcess.open(collector.pid)
            validate_collector(pinned.subject, collector_pid=collector.pid, collector_sha256=configuration["collector_sha256"],
                receiver_pid=os.getpid(), boot_id=subjects[0]["boot_id"], source_host=subjects[0]["source_host"])
            context = NetworkSensorContext("network-dns-dynamic:" + configuration["qualification_id"] + ":" + case,
                configuration["cluster_name"], subjects[0]["source_host"], collector.pid, 0, subjects[0]["boot_id"], "ambit-network-dns-dynamic",
                "0.2", configuration["collector_sha256"], os.uname().release, _file(Path("/sys/kernel/btf/vmlinux")),
                "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2, NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS,
                4194304, 25000, 253, 108, cgroup.stat().st_ino, str(cgroup), datetime.now(timezone.utc), started)
            _write(directory / "context.jsonl", encode_network_sensor_record(context))
            if case == "reader-loss":
                pinned.send(signal.SIGSTOP)
                stopped_subject = pinned.stopped()
                paused_time = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                reader_paused = True
            released = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            for descriptor in releases:
                os.write(descriptor, b"1")
            exits, remaining = [], set(children)
            deadline = time.monotonic() + 90
            while remaining:
                for pid in tuple(remaining):
                    found, status = os.waitpid(pid, os.WNOHANG)
                    if found:
                        remaining.remove(pid)
                        exits.append({"pid": pid, "status": status})
                if time.monotonic() >= deadline:
                    raise TimeoutError("DNS qualification children did not finish")
                time.sleep(0.01)
            finished = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            populated = "populated 1" in (cgroup / "cgroup.events").read_text()
            if populated:
                raise ValueError("DNS qualification cgroup is not quiescent")
            if any(value["status"] != 0 for value in exits):
                raise ValueError("DNS engineering workload failed independently of capture")
            if reader_paused:
                resumed_time = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                pinned.send(signal.SIGCONT)
                reader_paused = False
                resumed_subject = observe_controller_process(pid=collector.pid)
                _write(directory / "pause.json", _canonical({"schema_version": "ambit.controller-collector-pause/v0.1",
                    "collector": pinned.subject.document(), "stopped_collector": stopped_subject.document(),
                    "resumed_collector": resumed_subject.document(), "receiver_pid": os.getpid(), "pidfd_signalling": True,
                    "stopped_boottime_ns": paused_time, "release_boottime_ns": released,
                    "work_done_boottime_ns": finished, "resume_requested_boottime_ns": resumed_time}))
            pinned.send(signal.SIGTERM)
            returncode = collector.wait(timeout=30)
            stopped_time = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        _write(directory / "control.json", _canonical({"case": case, "subjects": subjects, "port": port, "exits": sorted(exits, key=lambda item: item["pid"]),
            "clock_ticks_per_second": os.sysconf("SC_CLK_TCK"), "started_boottime_ns": started, "ready_boottime_ns": ready_time,
            "released_boottime_ns": released, "finished_boottime_ns": finished, "stopped_boottime_ns": stopped_time,
            "collector_exit_code": returncode, "reader_paused": case == "reader-loss", "cgroup_populated_after": populated,
            "collector_subject": pinned.subject.document(), "receiver_pid": os.getpid()}))
        report = _verify_case(configuration, directory, case)
        _write(directory / "assessment.json", _canonical(report))
    finally:
        if collector is not None and collector.poll() is None:
            if reader_paused:
                if pinned is not None:
                    pinned.send(signal.SIGCONT)
                else:
                    collector.send_signal(signal.SIGCONT)
            if pinned is not None:
                pinned.send(signal.SIGTERM)
            else:
                collector.send_signal(signal.SIGTERM)
            try:
                collector.wait(timeout=10)
            except subprocess.TimeoutExpired:
                collector.kill()
                collector.wait(timeout=5)
        if pinned is not None:
            pinned.close()
        for descriptor in releases + ready_reads:
            os.close(descriptor)
        for pid in children:
            try:
                found, _ = os.waitpid(pid, os.WNOHANG)
                if not found:
                    os.kill(pid, signal.SIGKILL)
                    os.waitpid(pid, 0)
            except ChildProcessError:
                pass
        stopped.set()
        if server_thread is not None:
            server_thread.join(timeout=2)
        ipv4.close()
        ipv6.close()
        if wrong_peer is not None:
            wrong_peer.close()


def _verify_case(configuration: dict, directory: Path, case: str) -> dict:
    context = decode_network_sensor_record(trusted_file(directory / "context.jsonl", mode=0o400))
    control = json.loads(trusted_file(directory / "control.json", mode=0o400))
    fields = {"case", "subjects", "port", "exits", "clock_ticks_per_second", "started_boottime_ns", "ready_boottime_ns",
        "released_boottime_ns", "finished_boottime_ns", "stopped_boottime_ns", "collector_exit_code", "reader_paused", "cgroup_populated_after",
        "collector_subject", "receiver_pid"}
    if (not isinstance(context, NetworkSensorContext) or not isinstance(control, dict) or set(control) != fields
            or type(control["clock_ticks_per_second"]) is not int or control["clock_ticks_per_second"] < 1
            or type(control["port"]) is not int or not 1 <= control["port"] <= 65535
            or any(type(control[key]) is not int or control[key] < 0 for key in fields if key.endswith("boottime_ns"))):
        raise ValueError("dynamic DNS qualification control schema disagrees")
    raw, terminal = trusted_file(directory / "dns.raw", mode=0o400), trusted_file(directory / "terminal.json", mode=0o400)
    captured = build_dynamic_dns_capture(context, raw, terminal)
    validate_collector(_subject(control["collector_subject"]), collector_pid=context.collector_pid,
        collector_sha256=configuration["collector_sha256"], receiver_pid=control["receiver_pid"],
        boot_id=context.boot_id, source_host=context.node_name)
    if case == "reader-loss":
        pause = json.loads(trusted_file(directory / "pause.json", mode=0o400))
        verify_pause_evidence(pause, collector_pid=context.collector_pid, collector_sha256=configuration["collector_sha256"],
            boot_id=context.boot_id, source_host=context.node_name)
        if (pause["receiver_pid"] != control["receiver_pid"] or pause["collector"] != control["collector_subject"]
                or not control["ready_boottime_ns"] <= pause["stopped_boottime_ns"] <= control["released_boottime_ns"] == pause["release_boottime_ns"]
                or pause["work_done_boottime_ns"] != control["finished_boottime_ns"]
                or not pause["resume_requested_boottime_ns"] <= control["stopped_boottime_ns"]):
            raise ValueError("dynamic DNS reader pause and worker interval disagree")
    counters = json.loads(terminal)
    subjects = {item["pid"]: item for item in control["subjects"]}
    for item in subjects.values():
        observed = _subject(item["observation"])
        if (observed.pid != item["pid"] or observed.process_start_ticks != item["process_start_ticks"]
                or observed.source_host != item["source_host"] or observed.boot_id != item["boot_id"]
                or observed.cgroup_id != item["cgroup_id"] or observed.uid != configuration["execution_uid"]
                or observed.source_host != context.node_name or observed.boot_id != context.boot_id
                or _credentials(observed.proc_status, "Gid") != configuration["execution_gid"]):
            raise ValueError("dynamic DNS independent procfs witness disagrees")
    if (len(subjects) != (5 if case == "dynamic-subjects" else 1) or len(control["exits"]) != len(subjects)
            or {item["worker_index"] for item in subjects.values()} != set(range(len(subjects)))
            or {item["pid"] for item in control["exits"]} != set(subjects) or any(item["status"] for item in control["exits"])
            or context.sensor_binary_sha256 != configuration["collector_sha256"]
            or context.cluster_name != configuration["cluster_name"] or context.collector_euid != 0
            or context.scope_match is not NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
            or context.ring_buffer_capacity_bytes != 4194304 or context.drain_interval_microseconds != 25000
            or control["case"] != case or control["reader_paused"] is not (case == "reader-loss")
            or control["cgroup_populated_after"] is not False
            or not context.started_boot_ns == control["started_boottime_ns"] <= control["ready_boottime_ns"]
            <= control["released_boottime_ns"] <= control["finished_boottime_ns"] <= control["stopped_boottime_ns"]):
        raise ValueError("dynamic DNS qualification scope, control or interval disagrees")
    if (control["collector_exit_code"] != (0 if case == "dynamic-subjects" else 1)
            or (captured.status is NetworkSensorStatus.STOPPED) != (case == "dynamic-subjects")):
        raise ValueError("dynamic DNS qualification source quality disagrees with actual case")
    for record in captured.records:
        subject = subjects.get(record.pid)
        if (subject is None or record.tgid != record.pid or record.cgroup_id != subject["cgroup_id"]
                or subject["source_host"] != context.node_name or subject["boot_id"] != context.boot_id
                or record.uid != configuration["execution_uid"] or record.gid != configuration["execution_gid"]
                or record.network_namespace_inode != subject["network_namespace_inode"]
                or record.process_start_boot_ns * control["clock_ticks_per_second"] // 1_000_000_000 != subject["process_start_ticks"]
                or not control["released_boottime_ns"] <= record.query_boot_ns <= record.response_boot_ns <= control["finished_boottime_ns"]
                or record.server_port != control["port"]):
            raise ValueError("dynamic DNS actual caller identity or capture interval disagrees")
        index = subject["worker_index"]
        if (record.query_payload != _query(index)
                or (record.record_type == 1 and record.response_payload != _reply(_query(index)))):
            raise ValueError("dynamic DNS query/response bytes disagree with the independent engineering probe")
    if case == "dynamic-subjects":
        if (len(captured.records) != 9 or len(captured.query_attempts) != 4 or {item.pid for item in captured.records} != set(subjects)
                or len({item.socket_cookie for item in captured.records}) != 5
                or {item.transaction_id for item in captured.records} != {0x1234}
                or sum(item.record_type == 2 and item.result_errno in (1, 13) for item in captured.records) != 1
                or {item.address_family for item in captured.records} != {2, 10}
                or len({item.cgroup_id for item in captured.records}) != 2):
            raise ValueError("dynamic DNS multi-process/namespace/attempt coverage disagrees")
    elif case == "duplicate-key" and (not counters["sender_witness_conflicts"] or captured.events):
        raise ValueError("ambiguous DNS key was not rejected without attributed records")
    elif case == "pending-query" and (counters["pending_queries"] != 1 or captured.events or len(captured.query_attempts) != 1):
        raise ValueError("unanswered DNS query was not retained as incomplete")
    elif case == "wrong-peer" and (not counters["pending_misses"] or counters["pending_queries"] != 1 or captured.events or len(captured.query_attempts) != 1):
        raise ValueError("DNS response from the wrong peer was not rejected")
    elif case == "reader-loss" and (not counters["ring_reservation_failures"] or counters["queries_observed"] != 5000):
        raise ValueError("dynamic DNS reader loss was not actually observed")
    return {"case": case, "source_clean": captured.status is NetworkSensorStatus.STOPPED,
        "observation_count": len(captured.events), "caller_count": len(subjects), "native_counters": counters,
        "task_returncodes": [0] * len(subjects), "full_workflow_qualified": False}


def _replay(configuration: dict, root: Path) -> dict:
    reports = []
    for case in CASES:
        directory = root / case
        if {path.name for path in directory.iterdir()} != {"context.jsonl", "control.json", "dns.raw", "terminal.json", "collector.stderr", "assessment.json"} | ({"pause.json"} if case == "reader-loss" else set()):
            raise ValueError("dynamic DNS qualification case inventory disagrees")
        report = _verify_case(configuration, directory, case)
        if trusted_file(directory / "assessment.json", mode=0o400) != _canonical(report):
            raise ValueError("dynamic DNS qualification assessment disagrees on replay")
        reports.append(report)
    return {"schema_version": "ambit.network-dns-dynamic-qualification/v0.2", "qualification_id": configuration["qualification_id"],
        "runtime_sha256": configuration["runtime_sha256"], "cases": reports, "verification": "pass",
        "scope": "dynamic-UDP-DNS-caller-wire-engineering-cells", "full_workflow_qualified": False, "scientific_measurement": False}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--configuration", required=True, type=Path)
    parser.add_argument("--configuration-sha256", required=True)
    parser.add_argument("--manifest-sha256")
    arguments = parser.parse_args(argv)
    root = None
    try:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ValueError("dynamic DNS qualification requires Linux root")
        payload = trusted_file(arguments.configuration, mode=0o400)
        if hashlib.sha256(payload).hexdigest() != arguments.configuration_sha256:
            raise ValueError("dynamic DNS qualification configuration digest disagrees")
        configuration = _configuration(json.loads(payload))
        if payload != _canonical(configuration):
            raise ValueError("dynamic DNS qualification configuration is noncanonical")
        _sources(configuration)
        root = _OUTPUT / configuration["qualification_id"]
        if arguments.action == "run":
            if root.exists() or root.is_symlink():
                raise ValueError("dynamic DNS qualification requires an unused output")
            root.mkdir(mode=0o700)
            _write(root / "configuration.json", payload)
            _CGROUP.mkdir(mode=0o755, exist_ok=True)
            group = _CGROUP / configuration["qualification_id"]
            group.mkdir(mode=0o755)
            try:
                for case in CASES:
                    _case(configuration, root, case, group / case)
                report = _replay(configuration, root)
                _sources(configuration)
                _write(root / "qualification.json", _canonical(report))
                marker = _manifest(root, 0)
                _write(root / "SHA256SUMS", marker)
            except BaseException as exc:
                _write(root / "failure.json", _canonical({"exception_type": type(exc).__name__, "detail": str(exc)}))
                raise
        else:
            if {path.name for path in root.iterdir()} != set(CASES) | {"configuration.json", "qualification.json", "SHA256SUMS"}:
                raise ValueError("dynamic DNS qualification inventory disagrees")
            marker = trusted_file(root / "SHA256SUMS", mode=0o400)
            if (hashlib.sha256(marker).hexdigest() != arguments.manifest_sha256 or marker != _manifest(root, 0)
                    or trusted_file(root / "configuration.json", mode=0o400) != payload):
                raise ValueError("dynamic DNS qualification source manifest disagrees")
            report = _replay(configuration, root)
            _sources(configuration)
            if trusted_file(root / "qualification.json", mode=0o400) != _canonical(report) or marker != _manifest(root, 0):
                raise ValueError("dynamic DNS qualification semantic replay disagrees")
        print(json.dumps({**report, "package": str(root), "manifest_sha256": hashlib.sha256(marker).hexdigest()}, sort_keys=True, separators=(",", ":")))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"ambit-network-dns-dynamic-qualification: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65


if __name__ == "__main__":
    raise SystemExit(main())
