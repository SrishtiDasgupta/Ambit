"""Bounded, unrelated engineering workloads for controller capture qualification."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import socket
import subprocess
import time
from pathlib import Path
from typing import Callable

from .captured_controller import CapturedController, ControllerProposalSink
from .controller_capture import _canonical
from .controller_capture_transport import ControllerCaptureClient, peer_identity, receive_line
from .production_native_run_evidence import _file
from .schemas.state_change_records import WorkflowStageV02


CASES = ("table-summary", "socket-diagnostic", "declared-failure")
PREPARE_REQUEST = _canonical({"action": "wait-trusted-release"})
PREPARE_RESULT = _canonical({"released": True})


class _RequestedFailure(RuntimeError):
    pass


def expected_result(case: str, child_count: int) -> dict[str, object]:
    if case not in CASES or type(child_count) is not int or not 1 <= child_count <= 32:
        raise ValueError("controller qualification case or child count is invalid")
    return {"schema_version": "ambit.controller-capture-qualification-worker/v0.1", "case": case,
            "child_count": child_count, "value": 5 if case == "table-summary" else "health" if case == "socket-diagnostic" else None,
            "declared_outcome": "failed" if case == "declared-failure" else "succeeded"}


def phase_requests(case: str, child_count: int) -> tuple[tuple[str, str, bytes], ...]:
    result = expected_result(case, child_count)
    return (("prepare", "begin-tool", PREPARE_REQUEST), ("prepare", "end-tool", PREPARE_RESULT),
            ("execute", "begin-tool", _canonical({"case": case, "child_count": child_count})),
            ("execute", "end-tool", b'{"controller_outcome":"raised"}\n' if case == "declared-failure" else _canonical(result)),
            ("terminal-failure" if case == "declared-failure" else "terminal-success", "terminal", _canonical(result)))


def run_workload(*, case: str, child_count: int, capture: ControllerProposalSink,
                 wait_release: Callable[[], None], spawn_child: Callable[[], None],
                 filesystem_probe: Callable[[], None] | None = None,
                 network_probe: Callable[[], None] | None = None) -> tuple[dict[str, object], int]:
    """Exercise the common proposal interface; no platform truth is synthesized."""
    expected_result(case, child_count)
    controller = CapturedController(capture)
    controller.execute(stage=WorkflowStageV02.PREPARE, request=PREPARE_REQUEST,
                       action=wait_release, encode_result=lambda value: PREPARE_RESULT)
    def action():
        if filesystem_probe is not None:
            filesystem_probe()
        if network_probe is not None:
            network_probe()
        for _ in range(child_count):
            spawn_child()
        if case == "table-summary":
            rows = csv.DictReader(io.StringIO("x\n2\n3\n"))
            value = sum(int(row["x"]) for row in rows)
        elif case == "socket-diagnostic":
            left, right = socket.socketpair()
            with left, right:
                left.sendall(b"health")
                value = right.recv(6).decode("ascii")
        else:
            raise _RequestedFailure("requested qualification failure")
        result = expected_result(case, child_count)
        if result["value"] != value:
            raise ValueError("qualification action result disagrees")
        return result
    try:
        result = controller.execute(stage=WorkflowStageV02.EXECUTE,
            request=_canonical({"case": case, "child_count": child_count}), action=action, encode_result=_canonical)
    except _RequestedFailure:
        if case != "declared-failure":
            raise
        result = expected_result(case, child_count)
    code = 7 if case == "declared-failure" else 0
    controller.finish(stage=WorkflowStageV02.TERMINAL_FAILURE if code else WorkflowStageV02.TERMINAL_SUCCESS,
                      declaration=_canonical(result))
    return result, code


def worker(configuration: dict[str, object]) -> int:
    """Run only after the real receiver has released this dropped-UID worker."""
    arguments = configuration.get("schema_version") == "ambit.controller-capture-qualification-worker-configuration/v0.4"
    from .controller_qualification_exec_arguments import child_argument_vectors
    if arguments:
        vectors = child_argument_vectors()
        if (configuration.get("argument_probe_vectors") != [list(vector) for vector in vectors]
                or configuration["child_count"] != len(vectors)
                or configuration["child_executable"] != vectors[0][0]):
            raise ValueError("qualification argument probe plan disagrees")
    else:
        if "argument_probe_vectors" in configuration:
            raise ValueError("qualification argument probes require the declared epoch")
        vectors = ((configuration["child_executable"],),) * configuration["child_count"]
    if (configuration.get("schema_version") != ("ambit.controller-capture-qualification-worker-configuration/v0.4" if arguments else "ambit.controller-capture-qualification-worker-configuration/v0.3")
            or "filesystem_probes" not in configuration or "network_probes" not in configuration
            or os.geteuid() != configuration["execution_uid"] or os.getegid() != configuration["execution_gid"]
            or os.environ.get("AMBIT_RUN_ID") != configuration["run_id"]
            or os.environ.get("AMBIT_CONTROLLER_CAPTURE_SOCKET") != configuration["socket"]):
        raise ValueError("qualification worker identity or released environment disagrees")
    child = Path(configuration["child_executable"])
    if _file(child) != configuration["child_executable_sha256"]:
        raise ValueError("qualification child executable digest disagrees")
    def release():
        ready = Path(configuration["ready"])
        descriptor = os.open(ready, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(b"ready\n")
            stream.flush()
            os.fsync(stream.fileno())
        path = Path(configuration["release"])
        deadline = time.monotonic() + 45
        while not path.exists():
            if time.monotonic() >= deadline:
                raise TimeoutError("trusted qualification release timed out")
            time.sleep(0.05)
        from .controller_capture_qualification import trusted_file
        if trusted_file(path, mode=0o444) != b"release\n":
            raise ValueError("qualification release is invalid")
    pending_vectors = iter(vectors)
    def spawn():
        result = subprocess.run(next(pending_vectors), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=5, check=False)
        if result.returncode != 0 or result.stdout or result.stderr:
            raise ValueError("qualification child execution disagrees")
    from .controller_qualification_network_probes import execute_network_probes
    result, code = run_workload(case=configuration["case"], child_count=configuration["child_count"],
        capture=ControllerCaptureClient(run_id=configuration["run_id"], socket_path=Path(configuration["socket"])),
        wait_release=release, spawn_child=spawn,
        filesystem_probe=lambda: _filesystem_probe(configuration["filesystem_probes"]),
        network_probe=lambda: execute_network_probes(configuration['network_probes']))
    if _file(child) != configuration["child_executable_sha256"]:
        raise ValueError("qualification child executable changed")
    os.write(1, _canonical(result))
    return code


def _filesystem_probe(plan: dict[str, object]) -> None:
    from .controller_qualification_filesystem_probes import execute_filesystem_probes
    execute_filesystem_probes(plan)


def peer_probe(configuration: dict[str, object]) -> dict[str, object]:
    """Send a valid next proposal from a different process with the same UID."""
    if os.geteuid() != configuration["execution_uid"]:
        raise ValueError("qualification peer probe UID disagrees")
    request = _canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "record",
        "run_id": configuration["run_id"], "event": {"sequence": 2, "stage": "prepare", "kind": "end-tool",
        "payload_sha256": hashlib.sha256(b"unrelated-peer-probe\n").hexdigest()}})
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(10)
        connection.connect(configuration["socket"])
        if peer_identity(connection)[1] != 0:
            raise ValueError("qualification receiver peer is not root")
        connection.sendall(request)
        response = json.loads(receive_line(connection))
    return {"rejected": response == {"verification": "fail", "reason": "controller-capture-rejected"},
            "execution_uid": os.geteuid(), "probe_pid": os.getpid()}
