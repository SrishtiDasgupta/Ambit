"""Real socket subtree membership probes; independent replay never runs workers."""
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
import time
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .controller_capture import _canonical, _credentials, _subject, _cgroup_membership
from .controller_capture_fault_controls import validate_collector
from .controller_capture_linux import observe_controller_process
from .trusted_capture_inputs import trusted_file
from .controller_process_capture import _manifest
from .network_connect_qualification_capture import build_network_socket_operation_v03_stream
from .production_native_run_evidence import _file
from .production_native_run_evidence_cli import require_pinned_runtime
from .schemas.network_sensor_records import (
    NetworkOperation, NetworkSensorContext, NetworkSensorScopeMatch,
    NetworkSensorScopeType, NetworkSensorStatus, NetworkSocketEvent,
)
from .storage.jsonl_network_sensor_records import encode_network_sensor_record, decode_network_sensor_record

CASES = ("root", "existing-child", "late-nested-child", "outside-sibling")
ROLES = ("transfer", "shutdown")
REQUIRED = {"transfer": {NetworkOperation.BIND, NetworkOperation.LISTEN,
    NetworkOperation.ACCEPT, NetworkOperation.SEND, NetworkOperation.RECEIVE},
    "shutdown": {NetworkOperation.CONNECT, NetworkOperation.SHUTDOWN}}
OUTPUT = Path("/var/lib/ambit/qualification-evidence")
GROUPS = Path("/sys/fs/cgroup/ambit-socket-subtree-qualification")


def assess_descriptor_io(events: tuple, probes: tuple) -> int:
    """Require each pinned stimulus exactly once, including scalar/vector I/O.

    This follows assess_events' independent actor/interval/scope verification.
    Byte lengths distinguish the sequential calls in the frozen workload; no
    syscall identity is inferred for arbitrary application records.
    """
    expected = Counter((op, size) for size in (7, 11, 13)
        for op in (NetworkOperation.SEND, NetworkOperation.RECEIVE))
    transfers = tuple(e for e in events
        if e.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE))
    if (len(probes) != 4 or any(p['returncode'] != 0 for p in probes)
            or len(transfers) != 18):
        raise ValueError('descriptor I/O coverage disagrees')
    for probe in probes[:3]:
        observed = Counter((e.operation, e.bytes_transferred) for e in transfers
            if e.common.pid == probe['pid'] and e.errno == 0)
        if observed != expected:
            raise ValueError('descriptor I/O coverage disagrees')
    return len(transfers)


def assess_events(events: tuple, probes: tuple, required: set) -> int:
    """Match kernel actors to independently observed, sequential probe intervals."""
    if tuple(p["case"] for p in probes) != CASES or any(p["returncode"] != 0 for p in probes):
        raise ValueError("subtree probe set or task result disagrees")
    coverage = {case: set() for case in CASES[:3]}
    for event in events:
        actor = event.common
        matches = [p for p in probes if p["pid"] == actor.pid and p["released"] <= actor.boot_ns <= p["finished"]]
        if len(matches) != 1:
            raise ValueError("subtree event identity or interval disagrees")
        probe = matches[0]
        if probe["case"] == CASES[-1]:
            raise ValueError("subtree scope included outside sibling")
        if (actor.tgid != probe["pid"] or actor.cgroup_id != probe["cgroup_id"]
                or actor.uid != probe["uid"] or actor.gid != probe["gid"]
                or actor.network_namespace_inode != probe["network_namespace_inode"]):
            raise ValueError("subtree event identity disagrees")
        if event.operation not in required:
            raise ValueError("subtree producer operation disagrees")
        if event.errno != 0:
            raise ValueError("subtree probe operation failed")
        coverage[probe["case"]].add(event.operation)
    if any(operations != required for operations in coverage.values()):
        raise ValueError("subtree operation coverage is incomplete")
    return len(events)


def _clock() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _write(path: Path, payload: bytes) -> None:
    with path.open("xb") as stream:
        os.chmod(path, 0o400)
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _workload() -> None:
    with socket.socket() as server, socket.socket() as client:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        # Keep connect blocking so its syscall outcome is success rather than
        # EINPROGRESS; the parent enforces the complete worker deadline.
        client.connect(server.getsockname())
        accepted, _ = server.accept()
        with accepted:
            accepted.settimeout(5)
            client.sendall(b"subtree")
            if accepted.recv(7) != b"subtree":
                raise ValueError("probe payload disagrees")
            # os.read/readv bypass Python's timeout/poll adapter. Restore the
            # blocking fd mode; the parent bounds this entire probe by deadline.
            accepted.setblocking(True)
            if os.write(client.fileno(), b'w' * 11) != 11 or os.read(accepted.fileno(), 11) != b'w' * 11:
                raise ValueError('scalar descriptor probe disagrees')
            if os.writev(client.fileno(), (b'v' * 5, b'v' * 8)) != 13:
                raise ValueError('vector descriptor send disagrees')
            parts = (bytearray(5), bytearray(8))
            if os.readv(accepted.fileno(), parts) != 13 or b''.join(parts) != b'v' * 13:
                raise ValueError('vector descriptor receive disagrees')
            client.shutdown(socket.SHUT_WR)
    # Negative controls execute the same descriptor syscalls on non-sockets.
    # No matching network event may appear; exact transfer counts detect leaks.
    read_fd, write_fd = os.pipe()
    try:
        if os.write(write_fd, b'p' * 17) != 17 or os.read(read_fd, 17) != b'p' * 17:
            raise ValueError('pipe control disagrees')
        if os.writev(write_fd, (b'q' * 5, b'q' * 12)) != 17:
            raise ValueError('pipe vector control disagrees')
        parts = (bytearray(5), bytearray(12))
        if os.readv(read_fd, parts) != 17 or b''.join(parts) != b'q' * 17:
            raise ValueError('pipe vector receive disagrees')
    finally:
        os.close(read_fd)
        os.close(write_fd)
    with tempfile.TemporaryFile() as ordinary:
        if os.write(ordinary.fileno(), b'f' * 19) != 19:
            raise ValueError('file control disagrees')
        os.lseek(ordinary.fileno(), 0, os.SEEK_SET)
        if os.read(ordinary.fileno(), 19) != b'f' * 19:
            raise ValueError('file control disagrees')


def _probe(case: str, group: Path, uid: int, gid: int, *, workload=None) -> dict:
    release_read, release_write = os.pipe()
    ready_read, ready_write = os.pipe()
    parent = os.getpid()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(release_write); os.close(ready_read)
            os.setgroups([]); os.setgid(gid); os.setuid(uid)
            if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
                os._exit(126)
            os.write(ready_write, b"1"); os.close(ready_write)
            if os.read(release_read, 1) != b"1":
                os._exit(126)
            os.close(release_read)
            (_workload if workload is None else workload)()
            os._exit(0)
        except BaseException:
            os._exit(126)
    os.close(release_read); os.close(ready_write)
    reaped = False
    try:
        (group / "cgroup.procs").write_text(str(pid) + "\n")
        if not select.select((ready_read,), (), (), 5)[0] or os.read(ready_read, 2) != b"1":
            raise ValueError("subtree probe identity gate failed")
        observed = observe_controller_process(pid=pid)
        probe = {"case": case, "pid": pid, "cgroup_id": observed.cgroup_id,
            "uid": observed.uid, "gid": _credentials(observed.proc_status, "Gid"),
            "network_namespace_inode": Path(f"/proc/{pid}/ns/net").stat().st_ino,
            "observation": observed.document(), "released": _clock()}
        if observed.cgroup_id != group.stat().st_ino or probe["uid"] != uid or probe["gid"] != gid:
            raise ValueError("subtree blocked worker identity disagrees")
        os.write(release_write, b"1")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            found, status = os.waitpid(pid, os.WNOHANG)
            if found:
                reaped = True
                probe.update(finished=_clock(), returncode=os.waitstatus_to_exitcode(status))
                return probe
            time.sleep(0.01)
        raise ValueError("subtree worker timeout")
    finally:
        os.close(ready_read); os.close(release_write)
        if not reaped:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid, 0)


def _configuration(payload: bytes) -> dict:
    value = json.loads(payload)
    artifacts = ("runtime", "transfer", "transfer_bpf", "shutdown", "shutdown_bpf")
    fields = {"schema_version", "qualification_id", "uid", "gid", "python_sha256"} | set(artifacts) | {key + "_sha256" for key in artifacts}
    if (not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload
            or value["schema_version"] != "ambit.network-socket-subtree-qualification-configuration/v0.1"
            or not isinstance(value["qualification_id"], str)
            or re.fullmatch(r"network-socket-subtree-qualification-[A-Za-z0-9._-]{1,45}", value["qualification_id"]) is None
            or any(type(value[key]) is not int or not 0 < value[key] < 2**32 for key in ("uid", "gid"))):
        raise ValueError("subtree configuration invalid")
    for key in artifacts:
        path, digest = value[key], value[key + "_sha256"]
        if (not isinstance(path, str) or not Path(path).is_absolute() or str(Path(path)) != path
                or ".." in Path(path).parts or "\0" in path
                or not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None):
            raise ValueError("subtree artifact declaration invalid")
    if not isinstance(value["python_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", value["python_sha256"]) is None:
        raise ValueError("subtree interpreter digest invalid")
    return value


def _sources(config: dict) -> None:
    require_pinned_runtime(Path(config["runtime"]), config["runtime_sha256"])
    if hashlib.sha256(trusted_file(Path("/usr/bin/python3.10"), mode=0o755)).hexdigest() != config["python_sha256"]:
        raise ValueError("subtree interpreter digest disagrees")
    for key in ("runtime", "transfer", "transfer_bpf", "shutdown", "shutdown_bpf"):
        if hashlib.sha256(trusted_file(Path(config[key]), mode=0o444 if key.endswith("_bpf") else 0o555)).hexdigest() != config[key + "_sha256"]:
            raise ValueError("subtree artifact digest disagrees")


def _run(config: dict, root: Path) -> None:
    GROUPS.mkdir(mode=0o755, exist_ok=True)
    parent = GROUPS / config["qualification_id"]
    parent.mkdir(mode=0o755)
    target, sibling = parent / "target", parent / "sibling"
    target.mkdir(); sibling.mkdir()
    early = target / "early"
    early.mkdir()
    handles = []
    receiver = observe_controller_process(pid=os.getpid())
    ready_at = None
    try:
        for role in ROLES:
            directory = root / role
            directory.mkdir(mode=0o700)
            read_fd, write_fd = os.pipe()
            started = _clock()
            try:
                with (directory / "collector.stderr").open("xb") as stderr:
                    os.chmod(directory / "collector.stderr", 0o400)
                    process = subprocess.Popen((config[role], config[role + "_bpf"], str(target),
                        str(target.stat().st_ino), str(directory / "socket.raw"),
                        str(directory / "terminal.json"), str(write_fd)), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=stderr, pass_fds=(write_fd,),
                        cwd="/", env={"PATH": "/usr/bin:/bin", "LANG": "C"})
                handles.append(process)
            finally:
                os.close(write_fd)
            try:
                if not select.select((read_fd,), (), (), 30)[0] or os.read(read_fd, 2) != b"1" or process.poll() is not None:
                    raise ValueError(f"{role} subtree collector readiness failed")
            finally:
                os.close(read_fd)
            context = NetworkSensorContext("socket-subtree:" + config["qualification_id"] + ":" + role,
                "white-lion", receiver.source_host, process.pid, 0, receiver.boot_id, "ambit-socket-subtree-" + role,
                "0.1", config[role + "_sha256"], os.uname().release, _file(Path("/sys/kernel/btf/vmlinux")),
                "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2,
                NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS, 4194304, 100000, 253, 108,
                target.stat().st_ino, str(target), datetime.now(timezone.utc), started)
            collector_subject = observe_controller_process(pid=process.pid)
            validate_collector(collector_subject, collector_pid=process.pid,
                collector_sha256=config[role + "_sha256"], receiver_pid=os.getpid(),
                boot_id=receiver.boot_id, source_host=receiver.source_host)
            _write(directory / "collector-subject.json", _canonical(collector_subject.document()))
            _write(directory / "context.jsonl", encode_network_sensor_record(context))
        ready_at = _clock()
        late = early / "late"
        late.mkdir()
        created_at = _clock()
        probes = tuple(_probe(case, group, config["uid"], config["gid"])
            for case, group in zip(CASES, (target, early, late, sibling)))
        if any(process.poll() is not None for process in handles):
            raise ValueError("subtree collector exited before probe completion")
        if "populated 0" not in (parent / "cgroup.events").read_text().splitlines():
            raise ValueError("subtree probe cgroups are not empty")
        stop_at = _clock()
        for process in handles:
            process.send_signal(signal.SIGTERM)
        exits = [process.wait(timeout=30) for process in handles]
        _write(root / "control.json", _canonical({"probes": probes, "ready": ready_at,
            "late_created": created_at, "stop": stop_at, "exits": exits,
            "target_cgroup_id": target.stat().st_ino, "target_cgroup_path": str(target),
            "boot_id": receiver.boot_id, "source_host": receiver.source_host, "receiver_pid": os.getpid()}))
    finally:
        for process in handles:
            if process.poll() is None:
                process.kill()
            process.wait()


def _replay(config: dict, root: Path) -> dict:
    allowed = set(ROLES) | {"configuration.json", "control.json", "qualification.json", "SHA256SUMS"}
    if not {path.name for path in root.iterdir()} <= allowed:
        raise ValueError("subtree package inventory disagrees")
    control = json.loads(trusted_file(root / "control.json", mode=0o400))
    probes = tuple(control["probes"])
    expected_root = GROUPS / config["qualification_id"] / "target"
    if control["target_cgroup_path"] != str(expected_root):
        raise ValueError("subtree target path disagrees")
    expected_groups = (expected_root, expected_root / "early", expected_root / "early/late", expected_root.parent / "sibling")
    if (len(probes) != 4 or len({p["cgroup_id"] for p in probes}) != 4
            or probes[0]["cgroup_id"] != control["target_cgroup_id"]):
        raise ValueError("subtree probe topology disagrees")
    if (control["exits"] != [0, 0] or not control["ready"] <= control["late_created"] <= probes[0]["released"]
            or control["stop"] < max(p["finished"] for p in probes)):
        raise ValueError("subtree collector interval or exit disagrees")
    for probe, group in zip(probes, expected_groups):
        subject = _subject(probe["observation"])
        if (subject.pid != probe["pid"] or subject.cgroup_id != probe["cgroup_id"]
                or subject.uid != probe["uid"] or _credentials(subject.proc_status, "Gid") != probe["gid"]
                or probe["uid"] != config["uid"] or probe["gid"] != config["gid"]
                or subject.boot_id != control["boot_id"] or subject.source_host != control["source_host"]
                or Path("/sys/fs/cgroup" + _cgroup_membership(subject.proc_cgroup)) != group
                or not control["late_created"] <= probe["released"] < probe["finished"] <= control["stop"]):
            raise ValueError("subtree retained actor observation disagrees")
    summaries = []
    for role in ROLES:
        directory = root / role
        if {path.name for path in directory.iterdir()} != {
                "context.jsonl", "collector-subject.json", "socket.raw", "terminal.json", "collector.stderr"}:
            raise ValueError("subtree native inventory disagrees")
        context = decode_network_sensor_record(trusted_file(directory / "context.jsonl", mode=0o400))
        if (not isinstance(context, NetworkSensorContext) or context.collector_euid != 0
                or context.sensor_binary_sha256 != config[role + "_sha256"]
                or context.target_cgroup_id != control["target_cgroup_id"]
                or context.target_cgroup_path != control["target_cgroup_path"]
                or context.boot_id != control["boot_id"] or context.node_name != control["source_host"]
                or context.scope_type is not NetworkSensorScopeType.CGROUP_V2
                or context.scope_match is not NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS
                or context.ring_buffer_capacity_bytes != 4194304 or context.drain_interval_microseconds != 100000
                or context.started_boot_ns > control["ready"]):
            raise ValueError("subtree capture context disagrees")
        validate_collector(_subject(json.loads(trusted_file(directory / "collector-subject.json", mode=0o400))),
            collector_pid=context.collector_pid, collector_sha256=config[role + "_sha256"],
            receiver_pid=control["receiver_pid"], boot_id=context.boot_id, source_host=context.node_name)
        stream = build_network_socket_operation_v03_stream(context,
            trusted_file(directory / "socket.raw", mode=0o400),
            trusted_file(directory / "terminal.json", mode=0o400))
        if stream[-1].status is not NetworkSensorStatus.STOPPED:
            raise ValueError("subtree native capture is incomplete")
        events = tuple(item for item in stream if isinstance(item, NetworkSocketEvent))
        count = assess_events(events, probes, REQUIRED[role])
        if role == 'transfer':
            assess_descriptor_io(events, probes)
        summaries.append({"role": role, "event_count": count, "source_clean": True})
    return {"schema_version": "ambit.network-socket-subtree-qualification/v0.2",
        "descriptor_io_coverage": ['send/recv', 'write/read', 'writev/readv'],
        "non_socket_controls": ['pipe', 'regular-file'],
        "qualification_id": config["qualification_id"], "cases": list(CASES),
        "producers": summaries, "verification": "pass", "full_workflow_qualified": False,
        "scientific_measurement": False, "loss_and_interruption_qualified": False}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "verify"))
    parser.add_argument("--configuration", type=Path, required=True)
    parser.add_argument("--configuration-sha256", required=True)
    parser.add_argument("--manifest-sha256")
    args = parser.parse_args()
    try:
        if sys.platform != "linux" or os.geteuid() != 0:
            raise ValueError("subtree qualification requires root Linux")
        payload = trusted_file(args.configuration, mode=0o400)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
            raise ValueError("subtree configuration digest disagrees")
        config = _configuration(payload)
        _sources(config)
        root = OUTPUT / config["qualification_id"]
        if args.action == "run":
            root.mkdir(mode=0o700)
            _write(root / "configuration.json", payload)
            try:
                _run(config, root)
                # Native collector creates private writable outputs; seal only
                # after it has been reaped, before independent replay.
                for role in ROLES:
                    for name in ("socket.raw", "terminal.json"):
                        (root / role / name).chmod(0o400)
                report = _replay(config, root)
                _sources(config)
                _write(root / "qualification.json", _canonical(report))
                _write(root / "SHA256SUMS", _manifest(root, 0))
            except BaseException as exc:
                _write(root / "failure.json", _canonical({"detail": str(exc)}))
                raise
        else:
            manifest = trusted_file(root / "SHA256SUMS", mode=0o400)
            if hashlib.sha256(manifest).hexdigest() != args.manifest_sha256 or _manifest(root, 0) != manifest:
                raise ValueError("subtree manifest disagrees")
            if trusted_file(root / "configuration.json", mode=0o400) != payload:
                raise ValueError("subtree retained configuration disagrees")
            report = _replay(config, root)
            if trusted_file(root / "qualification.json", mode=0o400) != _canonical(report):
                raise ValueError("subtree semantic replay disagrees")
            _sources(config)
        print(_canonical({**report, "manifest_sha256": _file(root / "SHA256SUMS")}).decode(), end="")
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        print(f"ambit-network-socket-subtree-qualification: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 65


if __name__ == "__main__":
    raise SystemExit(main())
