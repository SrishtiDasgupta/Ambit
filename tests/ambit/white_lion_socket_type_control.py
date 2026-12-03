"""Private White Lion control for the unsupported-type diagnostic, invoked by Ansible."""
import base64
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import select
import signal
import subprocess
import sys
import tempfile
import time


# The control uses two sockets in a single known process and records an independent clock interval.
WORKLOAD = """
import contextlib, errno, json, os, socket, sys, tempfile, time
kind, repetitions, form, extra = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int(sys.argv[4])
with contextlib.ExitStack() as stack:
    begin = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    address = None
    if form == 'pair':
        first, second = socket.socketpair(socket.AF_UNIX, kind)
        stack.enter_context(first)
        stack.enter_context(second)
    else:
        directory = stack.enter_context(tempfile.TemporaryDirectory())
        os.chdir(directory)
        address = 'peer.sock' if form == 'pathname' else chr(0) + 'ambit-' + str(os.getpid())
        server = stack.enter_context(socket.socket(socket.AF_UNIX, kind))
        server.bind(address)
        server.listen(1)
        first = stack.enter_context(socket.socket(socket.AF_UNIX, kind))
        first.connect(address)
        second, _ = server.accept()
        stack.enter_context(second)
    for i in range(repetitions):
        assert first.send(b'x') == 1 and second.recv(1) == b'x'
    if extra:
        assert first.send(b'') == 0 and second.recv(1) == b''
        try:
            second.recv(1, socket.MSG_DONTWAIT)
        except BlockingIOError as e:
            assert e.errno == errno.EAGAIN
        else:
            raise AssertionError('expected an empty receive queue')
        first.shutdown(socket.SHUT_WR)
    end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
print(json.dumps(dict(pid=os.getpid(), begin=begin, end=end, repetitions=repetitions, address=address, again_errno=errno.EAGAIN)))
"""

UNSUPPORTED_RECEIVE = """
import errno, json, os, socket, sys, time
from pathlib import Path
with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as sock:
    sock.bind(('127.0.0.1', 0))
    (Path(sys.argv[3]) / 'cgroup.procs').write_text(str(os.getpid()))
    begin = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
    for _ in range(int(sys.argv[2])):
        try:
            sock.recv(64, socket.MSG_DONTWAIT)
        except BlockingIOError as exc:
            assert exc.errno == errno.EAGAIN
        else:
            raise AssertionError('expected an empty receive queue')
    end = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
print(json.dumps(dict(pid=os.getpid(), begin=begin, end=end)))
"""


def cell(work, collector, obj, kind, repetitions, form, mode):
    import socket
    account = pwd.getpwnam("nobody")
    raw_socket = mode == "candidate-diagnose"
    group = Path(tempfile.mkdtemp(prefix="ambit-socket-type-", dir="/sys/fs/cgroup"))
    def enter():
        (group / "cgroup.procs").write_text(str(os.getpid()))
        if not raw_socket:
            os.setgroups([])
            os.setgid(account.pw_gid)
            os.setuid(account.pw_uid)
    try:
        read_fd, write_fd = os.pipe()
        terminal = work / "terminal.json"
        with (work / "stderr").open("wb") as errors:
            start_utc = datetime.now(timezone.utc).isoformat()
            start_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            proc = subprocess.Popen([collector, obj, group, str(group.stat().st_ino), work / "events.raw",
                                     terminal, str(write_fd)], pass_fds=(write_fd,), stderr=errors)
            os.close(write_fd)
            try:
                if not select.select([read_fd], [], [], 30)[0] or os.read(read_fd, 1) != b"1":
                    raise ValueError("collector startup: " + (work / "stderr").read_text()[-2400:])
                extra = mode != "diagnose" and kind == socket.SOCK_SEQPACKET
                child = subprocess.run(["/usr/bin/python3", "-IB", "-c", UNSUPPORTED_RECEIVE if raw_socket else WORKLOAD,
                                        str(int(kind)), str(repetitions), str(group) if raw_socket else form, str(int(extra))],
                                       cwd="/tmp", preexec_fn=None if raw_socket else enter,
                                       text=True, capture_output=True, timeout=15)
                if child.returncode:
                    raise RuntimeError(child.stderr)
                actor = json.loads(child.stdout)
            finally:
                os.close(read_fd)
                if proc.poll() is None:
                    proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
        raw = (work / "stderr").read_text()
        outcome = json.loads(terminal.read_bytes())
        rows = [dict((k, int(v)) for k,v in re.findall(r"(\w+)=(\d+)", line))
                for line in raw.splitlines() if ": unsupported-type " in line]
        total = repetitions if raw_socket else (
            2 * repetitions if mode == "diagnose" and kind == socket.SOCK_SEQPACKET else 0)
        assert (proc.returncode, outcome["disposition"]) == ((1, "detected-incomplete") if total else (0, "clean")), raw
        if total:
            assert f"detail_unsupported_socket_type={total} " in raw and outcome["pending_update_failures"] == total, raw
            assert len(rows) == min(total, 64)
            assert f"unsupported-type-summary total={total} reported={len(rows)} unreported={total-len(rows)}" in raw
            assert len({(r["entry_boot_ns"], r["operation"]) for r in rows}) == len(rows)
            family, protocol = (socket.AF_INET, socket.IPPROTO_ICMP) if raw_socket else (socket.AF_UNIX, 0)
            for r in rows:
                assert (r["family"], r["type"], r["protocol"]) == (family, kind, protocol)
                assert r["tgid"] == r["tid"] == actor["pid"] and r["cgroup_id"] == group.stat().st_ino
                assert actor["begin"] <= r["entry_boot_ns"] <= actor["end"]
            if raw_socket:
                assert {r["operation"] for r in rows} == {6} and outcome["events_written"] == 0
            else:
                assert {r["operation"] for r in rows} == {5, 6}
        else:
            expected = repetitions * 2 + 3 * int(extra) + 3 * int(form != "pair")
            if mode == "connection":
                expected = int(extra) + int(form != "pair")
            assert outcome["events_written"] == expected and not rows, (mode, form, outcome, raw)
        return dict(kind=int(kind), form=form, source=mode, actor=actor, disposition=outcome["disposition"], rejected=total,
                    reported=len(rows), unreported=total-len(rows), written=outcome["events_written"],
                    cgroup_id=group.stat().st_ino, cgroup_path=str(group), collector_pid=proc.pid,
                    start_utc=start_utc, start_ns=start_ns, example=rows[:1],
                    wire=base64.b64encode((work / "events.raw").read_bytes()).decode("ascii"))
    finally:
        group.rmdir()


def main():
    import socket
    if os.uname().nodename != "white-lion-node3" or os.geteuid() != 0:
        raise RuntimeError("requires the designated White Lion control host")
    mode = sys.argv[1]
    if mode not in ("diagnose", "transfer", "candidate-diagnose"):
        raise ValueError("invalid control mode")
    wire_version = int(sys.argv[2])
    if wire_version not in (3, 4):
        raise ValueError("invalid socket ABI version")
    built = json.load(sys.stdin)
    assert built["host"] == "white-lion-login" and built["rc"] == 0
    pins = {Path(path): pin for pin, path in re.findall(r"^([0-9a-f]{64})  (/[^\n]+)$", built["stdout"], re.M)}
    with tempfile.TemporaryDirectory(prefix="ambit-socket-type-") as scratch:
        work = Path(scratch)
        assets = []
        required = ["ambit-network-transfer-subtree-v01", "network_socket_transfer_subtree.bpf.o"]
        if mode == "transfer":
            required.extend(["ambit-network-shutdown-subtree-v01", "network_socket_shutdown_subtree.bpf.o"])
        for name in required:
            (path, pin), = [(p,h) for p,h in pins.items() if p.name == name]
            blob = subprocess.check_output(["/usr/sbin/runuser", "-u", "user_srishti", "--", "/bin/cat", path])
            assert hashlib.sha256(blob).hexdigest() == pin
            target = work / name
            target.write_bytes(blob)
            target.chmod(0o500)
            assets.append(target)
        results = []
        cases = [(socket.SOCK_STREAM, 1, "pair"), (socket.SOCK_SEQPACKET, 1, "pair")]
        if mode == "candidate-diagnose":
            cases = [(socket.SOCK_RAW, 80, "loopback-receive")]
        elif mode == "diagnose":
            cases.append((socket.SOCK_SEQPACKET, 40, "pair"))
        else:
            cases.extend((socket.SOCK_SEQPACKET, 1, form) for form in ("abstract", "pathname"))
        for source, pair in [(mode, assets[:2]), ("connection", assets[2:])]:
            if pair:
                for n, (kind, count, form) in enumerate(cases):
                    directory = work / f"{source}-{n}"
                    directory.mkdir()
                    results.append(cell(directory, *pair, kind, count, form, source))
        print(json.dumps(dict(host=os.uname().nodename, kernel=os.uname().release, mode=mode, wire_version=wire_version,
                              build={p.name:v for p,v in pins.items()},
                              boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                              btf_sha256=hashlib.sha256(Path("/sys/kernel/btf/vmlinux").read_bytes()).hexdigest(),
                              cells=results), sort_keys=True))


def replay(receipt):
    saved = json.loads(receipt.read_bytes())
    assert saved["rc"] == 0
    print(json.dumps(replay_capture(json.loads(saved["stdout"]))))


def replay_capture(capture):
    """Compare the real reader's output with the socket actor's independent call sequence."""
    from src.ambit.network_socket_record_decoder import NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04, decode_network_socket_record
    from src.ambit.network_socket_operation_v03 import NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
    from src.ambit.network_operation_normalizer import normalize_network_event
    from src.ambit.schemas.network_operation_records import NetworkOperationRecordValidationError
    from src.ambit.schemas.network_sensor_records import NetworkSensorContext, NetworkSensorScopeMatch, NetworkSensorScopeType

    version = capture.get("wire_version", 4)
    width = {3: NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03, 4: NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04}[version]
    expected_cells = {(source, kind, form) for source in ("transfer", "connection")
                      for kind, form in ((1, "pair"), (5, "pair"), (5, "abstract"), (5, "pathname"))}
    counts = Counter()
    canonical = Counter()
    unresolved = Counter()
    for cell_result in capture["cells"]:
        source, kind, form = (cell_result[k] for k in ("source", "kind", "form"))
        expected_cells.remove((source, kind, form))
        named = form != "pair"
        actor = cell_result["actor"]
        transport = "unix-seqpacket" if kind == 5 else "unix-stream"
        binary = "ambit-network-" + ("shutdown" if source == "connection" else "transfer") + "-subtree-v01"
        context = NetworkSensorContext(
            "network-sensor:socket-type-control", "white-lion", capture["host"], cell_result["collector_pid"], 0,
            capture["boot_id"], binary, "dynamic-v2-pathname" if version == 4 else "dynamic-v2", capture["build"][binary], capture["kernel"],
            capture["btf_sha256"], "ambit.network-capture/v0.2", NetworkSensorScopeType.CGROUP_V2,
            NetworkSensorScopeMatch.TARGET_AND_DESCENDANTS, 4194304, 100000, 253, 108, cell_result["cgroup_id"],
            cell_result["cgroup_path"], datetime.fromisoformat(cell_result["start_utc"]), cell_result["start_ns"])
        if source == "connection":
            expected = ([("connect", None, 0)] if named else []) + ([("shutdown", None, 0)] if kind == 5 else [])
        else:
            expected = [(op, None, 0) for op in ("bind", "listen", "accept")] if named else []
            expected += [("send", 1, 0), ("receive", 1, 0)]
            if kind == 5:
                expected += [("send", 0, 0), ("receive", 0, 0), ("receive", None, actor["again_errno"])]
        wire = base64.b64decode(cell_result["wire"], validate=True)
        assert cell_result["disposition"] == "clean" and len(wire) == len(expected) * width
        cookies = {}
        for i, (operation, returned, error) in enumerate(expected):
            record = decode_network_socket_record(wire[i*width:(i+1)*width])
            event = record.to_network_socket_event(sensor_instance_id=context.sensor_instance_id, sequence=i+1)
            assert record.entry_boot_ns >= actor["begin"] and record.exit_boot_ns <= actor["end"]
            assert event.common.pid == event.common.tgid == actor["pid"] and event.common.cgroup_id == cell_result["cgroup_id"]
            assert (event.operation.value, event.bytes_transferred, event.errno) == (operation, returned, error)
            endpoint = event.remote_endpoint or event.local_endpoint
            assert record.transport.value == endpoint.transport.value == transport
            has_name = named and operation not in ("receive", "accept")
            assert endpoint.unix_address_type.value == (form if has_name else "unnamed")
            assert endpoint.address == (actor["address"].encode() if has_name else b"")
            if has_name and form == "pathname" and operation in ("connect", "send"):
                assert (endpoint.unix_path_context is not None) == (version == 4)
            if operation in ("send", "receive"):
                assert cookies.setdefault(operation, event.socket_cookie) == event.socket_cookie
            counts[transport] += 1
            try:
                normalized = normalize_network_event(run_id="socket-type-control", artifact_id=f"{source}-{kind}-{form}",
                                                     context=context, event=event)
            except NetworkOperationRecordValidationError as exc:
                assert form == "pathname" and has_name and endpoint.unix_path_context is None
                assert "relative Unix endpoint requires path context" in str(exc)
                unresolved[operation] += 1
            else:
                chosen = normalized.remote_endpoint or normalized.local_endpoint
                assert normalized.operation.value == f"network.{operation}" and chosen.endpoint.transport.value == transport
                canonical[transport] += 1
        if len(cookies) == 2:
            assert cookies["send"] != cookies["receive"]
    assert not expected_cells
    expected_missing = {"bind": 1, "listen": 1, "shutdown": 1}
    if version == 3:
        expected_missing.update(connect=1, send=2)
    assert unresolved == expected_missing
    return dict(host=capture["host"], wire_version=version, replayed=dict(counts), canonical=dict(canonical),
                relative_path_without_identity=dict(unresolved), cells=len(capture["cells"]))


if __name__ == "__main__":
    if sys.argv[1:2] == ["replay"]:
        replay(Path(sys.argv[2]))
    else:
        main()
