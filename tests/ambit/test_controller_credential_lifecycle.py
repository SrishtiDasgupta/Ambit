from __future__ import annotations

import errno
import hashlib
import itertools
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from src.ambit import controller_credential_lifecycle as lifecycle
from src.ambit.controller_capture import _canonical
from src.ambit.controller_capture_transport import handle_controller_capture_request
from src.ambit.storage.json_credential_context_configuration import encode_credential_classification_manifest
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_controller_capture_launcher import profile
from tests.ambit.test_controller_credential_capture import Backend
from tests.ambit.test_credential_context_capture_run import _manifest, _proc


def fixture(tmp_path, monkeypatch, *, actor=None):
    tmp_path.chmod(0o700)
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = "d" * 64
    clock = itertools.count(10, 10)
    captured._clock = lambda: next(clock)
    policy = tmp_path / "classification.json"
    captured._write(policy, encode_credential_classification_manifest(_manifest()))
    output = tmp_path / "output"
    output.mkdir(mode=0o700)
    plan = {**profile(), "run_id": frozen.run_id, "schema_version": "ambit.controller-launch-plan/v0.6",
            "output_directory": str(output), "credential_classification": str(policy),
            "credential_classification_sha256": hashlib.sha256(policy.read_bytes()).hexdigest()}
    for role in ("filesystem", "executable", "network"):
        plan[role + "_capture_profile"] = "/var/lib/" + role + ".json"
        plan[role + "_capture_profile_sha256"] = "c" * 64
    path = tmp_path / "launch.json"
    captured._write(path, _canonical(plan))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    lifecycle.initialize_controller_credentials(store=captured, launch_plan=path, launch_plan_sha256=digest)
    captured.enroll(run_id=frozen.run_id, subject=subject() if actor is None else actor,
                    requester_uid=captured.trusted_uid, launch_plan_sha256=digest)
    backend = Backend(_proc(tmp_path), frozen)
    backend.observations = itertools.repeat(subject())
    backend.clock = clock
    monkeypatch.setattr(lifecycle, "ControllerCredentialBackend", lambda: backend)
    arguments = dict(store=captured, launch_plan=path, launch_plan_sha256=digest)
    return captured, frozen, output, arguments


def record(captured, frozen, arguments, sequence=1, terminal=False):
    event = {"sequence": sequence, "stage": "terminal-success" if terminal else "prepare",
             "kind": "terminal" if terminal else "begin-tool", "payload_sha256": "b" * 64}
    payload = _canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "record",
                          "run_id": frozen.run_id, "event": event})
    return handle_controller_capture_request(store=captured, peer_pid=1234, peer_uid=frozen.execution_uid,
        payload=payload, observer=lambda pid: subject(),
        after_record=lambda run_id, request, receipt: lifecycle.capture_controller_credential_boundary(
            **arguments, request=request, receipt=receipt))


def finish(captured, frozen, output, arguments, *, actor=None):
    actor = subject() if actor is None else actor
    captured._write(output / "task-exit.json", _canonical({"schema_version": "ambit.controller-observed-task-exit/v0.1",
        "run_id": frozen.run_id, "source_host": actor.source_host, "boot_id": actor.boot_id,
        "clock_domain_id": "linux-boottime:" + actor.boot_id, "controller_process_identity": actor.process_identity,
        "pid": actor.pid, "target_cgroup_id": actor.cgroup_id, "process_returncode": 0, "controller_finished_boottime_ns": 10000}))
    return lifecycle.finalize_controller_credentials(**arguments, controller_finished_boottime_ns=10000)


def test_every_acknowledged_boundary_has_an_exact_replayable_snapshot(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    first = record(captured, frozen, args)
    assert json.loads(first)["verification"] == "pass"
    # Retransmission replays the retained snapshot; it cannot sample a new instant.
    root = output / "credential-capture"
    marker = (root / "proposal-000001/SHA256SUMS").read_bytes()
    assert record(captured, frozen, args) == first
    assert (root / "proposal-000001/SHA256SUMS").read_bytes() == marker
    record(captured, frozen, args, sequence=2, terminal=True)
    report = finish(captured, frozen, output, args)
    assert report["request_boundary_count"] == 2
    assert report["annotation_count"] == 2
    assert report["continuous_coverage"] is False
    assert report["full_workflow_qualified"] is False
    assert lifecycle.verify_controller_credential_lifecycle(**args, expected_manifest_sha256=report["manifest_sha256"]) == report


def test_snapshot_failure_has_no_success_ack_and_cannot_be_retried_away(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    def failure(**kwargs):
        raise ValueError("snapshot unavailable")
    monkeypatch.setattr(lifecycle, "capture_controller_credentials", failure)
    with pytest.raises(ValueError, match="snapshot"):
        record(captured, frozen, args)
    assert (output / "credential-capture/failure.json").is_file()
    with pytest.raises(ValueError, match="failed"):
        record(captured, frozen, args)
    assert not (output / "credential-capture/SHA256SUMS").exists()


def test_missing_boundary_cannot_be_synthesized_after_exit(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    captured.record(run_id=frozen.run_id, request={"sequence": 1, "stage": "terminal-success", "kind": "terminal", "payload_sha256": "b" * 64},
                    peer_pid=1234, peer_uid=frozen.execution_uid, subject=subject())
    with pytest.raises(ValueError, match="coverage"):
        finish(captured, frozen, output, args)
    assert not (output / "credential-capture/SHA256SUMS").exists()


def test_incomplete_workflow_retains_verified_snapshots_without_claiming_terminal_coverage(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args)
    with pytest.raises(lifecycle.ControllerCredentialLifecycleIncompleteError) as failure:
        finish(captured, frozen, output, args)
    prefix = failure.value.prefix
    assert prefix["snapshot_count"] == 1
    assert prefix["annotation_count"] == 1
    assert prefix["complete"] is False
    assert prefix["continuous_coverage"] is False
    assert prefix["reason"] == "controller-terminal-proposal-missing"
    assert prefix["terminal_snapshot"] == "unavailable"
    assert prefix["task_exit_sha256"] == hashlib.sha256((output / "task-exit.json").read_bytes()).hexdigest()
    assert prefix["terminal_proposal_received"] is False
    assert not (output / "credential-capture/SHA256SUMS").exists()
    assert lifecycle.verify_controller_credential_prefix(**args)["snapshot_count"] == 1


@pytest.mark.parametrize("after_sample", [False, True])
def test_exit_during_terminal_snapshot_keeps_verified_prefix(tmp_path, monkeypatch, after_sample):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args)
    root = output / "credential-capture"
    previous = (root / "proposal-000001/SHA256SUMS").read_bytes()
    backend = lifecycle.ControllerCredentialBackend()
    missing = FileNotFoundError(errno.ENOENT, "process exited",
                                str(backend.proc_root / str(subject().pid) / "exe"))
    observations = iter([subject(), missing] if after_sample else [missing])

    def observe(_pid):
        value = next(observations)
        if isinstance(value, OSError):
            raise value
        return value

    monkeypatch.setattr(backend, "observe", observe)
    with pytest.raises(FileNotFoundError):
        record(captured, frozen, args, sequence=2, terminal=True)
    with pytest.raises(lifecycle.ControllerCredentialLifecycleIncompleteError) as failure:
        finish(captured, frozen, output, args)
    prefix = failure.value.prefix
    assert prefix["terminal_proposal_received"] is True
    assert prefix["terminal_snapshot"] == "unavailable"
    assert prefix["unavailable_snapshot_sequence"] == 2
    assert prefix["snapshot_count"] == 1
    assert prefix["complete"] is False
    assert (root / "proposal-000001/SHA256SUMS").read_bytes() == previous
    assert not (root / "proposal-000002/SHA256SUMS").exists()
    assert not (root / "SHA256SUMS").exists()
    captured._write(output / "credential-prefix.json", _canonical(prefix))
    assert lifecycle.verify_controller_credential_exit_prefix(**args) == prefix

    path = output / "task-exit.json"
    path.chmod(0o600)
    path.write_bytes(path.read_bytes().replace(b'"process_returncode":0', b'"process_returncode":1'))
    path.chmod(0o400)
    with pytest.raises(ValueError, match="prefix replay"):
        lifecycle.verify_controller_credential_exit_prefix(**args)


def test_unrelated_missing_file_cannot_be_classified_as_process_exit(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args)
    backend = lifecycle.ControllerCredentialBackend()

    def unrelated(_pid):
        raise FileNotFoundError(errno.ENOENT, "unrelated input missing", "/unrelated")

    monkeypatch.setattr(backend, "observe", unrelated)
    with pytest.raises(FileNotFoundError):
        record(captured, frozen, args, sequence=2, terminal=True)
    with pytest.raises(ValueError, match="capture failed") as failure:
        finish(captured, frozen, output, args)
    assert not isinstance(failure.value, lifecycle.ControllerCredentialLifecycleIncompleteError)


@pytest.mark.skipif(sys.platform != "linux" or os.getuid() != subject().uid,
                    reason="native socket and procfs regression runs as the workflow UID")
def test_reaped_controller_leaves_pending_terminal_message_without_a_snapshot(tmp_path, monkeypatch):
    from src.ambit.controller_capture_linux import observe_controller_process
    from src.ambit.controller_capture_transport import peer_identity, receive_line

    payload = _canonical({"schema_version": "ambit.controller-capture-proposal/v0.1", "action": "record",
        "run_id": "controller-a", "event": {"sequence": 1, "stage": "terminal-success",
        "kind": "terminal", "payload_sha256": "b" * 64}})
    child_script = """
import socket, sys
print('ready', flush=True)
if sys.stdin.buffer.read(1) != b'x':
    raise SystemExit(2)
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
    sock.connect(b'\\0' + sys.argv[1].encode())
    sock.sendall(bytes.fromhex(sys.argv[2]))
"""
    address = f"ambit-credential-exit-test-{os.getpid()}"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
        listener.bind(b"\0" + address.encode())
        listener.listen(1)
        listener.settimeout(5)
        with subprocess.Popen([sys.executable, "-I", "-S", "-c", child_script, address, payload.hex()],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
            assert child.stdout.readline() == b"ready\n"
            actor = observe_controller_process(pid=child.pid)
            captured, frozen, output, args = fixture(tmp_path, monkeypatch, actor=actor)
            child.stdin.write(b"x")
            child.stdin.flush()
            with listener.accept()[0] as connection:
                connection.settimeout(5)
                pid, uid, _ = peer_identity(connection)
                assert (pid, uid) == (actor.pid, actor.uid)
                assert child.wait(timeout=5) == 0
                pending = receive_line(connection)
            with pytest.raises((OSError, ValueError)):
                handle_controller_capture_request(store=captured, peer_pid=pid, peer_uid=uid, payload=pending)
    with pytest.raises(lifecycle.ControllerCredentialLifecycleIncompleteError) as failure:
        finish(captured, frozen, output, args, actor=actor)
    assert failure.value.prefix["terminal_snapshot"] == "unavailable"
    assert failure.value.prefix["terminal_proposal_received"] is False
    assert failure.value.prefix["snapshot_count"] == 0
    assert not (output / "credential-capture/SHA256SUMS").exists()


def test_invalid_peer_does_not_trigger_sampling(tmp_path, monkeypatch):
    captured, frozen, _output, _args = fixture(tmp_path, monkeypatch)
    payload = _canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "record", "run_id": frozen.run_id,
                          "event": {"sequence": 1, "stage": "prepare", "kind": "begin-tool", "payload_sha256": "b" * 64}})
    sampled = []
    with pytest.raises(ValueError, match="peer identity"):
        handle_controller_capture_request(store=captured, peer_pid=999, peer_uid=frozen.execution_uid, payload=payload,
            observer=lambda pid: subject(), after_record=lambda *args: sampled.append(args))
    assert sampled == []


def test_receiver_service_uses_its_frozen_profile_and_samples_before_ack(tmp_path, monkeypatch):
    import threading
    from src.ambit.controller_launch_service import ControllerLaunchService
    from src.ambit import controller_capture_transport as transport
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    profiles = tmp_path / "profiles"
    profiles.mkdir(mode=0o700)
    captured._write(profiles / (frozen.run_id + ".json"), args["launch_plan"].read_bytes())
    service = ControllerLaunchService(store=captured, profile_root=profiles, runtime=tmp_path / "runtime.pyz", stopped=threading.Event())
    monkeypatch.setattr(transport, "observe_controller_process", lambda **kwargs: subject())
    payload = _canonical({"schema_version": "ambit.controller-capture-request/v0.1", "action": "record", "run_id": frozen.run_id,
                          "event": {"sequence": 1, "stage": "prepare", "kind": "begin-tool", "payload_sha256": "b" * 64}})
    try:
        response = service.record(payload=payload, peer_pid=1234, peer_uid=frozen.execution_uid)
        assert json.loads(response)["verification"] == "pass"
        assert (output / "credential-capture/proposal-000001/SHA256SUMS").is_file()
        assert service.record(payload=payload, peer_pid=1234, peer_uid=frozen.execution_uid) == response
        # After the launcher observes exit, late delivery cannot change the
        # sealed diagnostic inputs even if the socket still has pending data.
        with pytest.raises(lifecycle.ControllerCredentialLifecycleIncompleteError):
            finish(captured, frozen, output, args)
        late = json.loads(payload)
        late["event"].update(sequence=2, stage="terminal-success", kind="terminal")
        with pytest.raises(ValueError, match="observed exit"):
            service.record(payload=_canonical(late), peer_pid=1234, peer_uid=frozen.execution_uid)
        assert len(captured._load(frozen.run_id)[1]) == 1
    finally:
        service.close()


def test_interruption_prefix_stays_unsealed_and_replays_only_retained_boundaries(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args)
    prefix = lifecycle.verify_controller_credential_prefix(**args)
    assert prefix == {"snapshot_count": 1, "annotation_count": 1, "complete": False, "continuous_coverage": False}
    assert not (output / "credential-capture/SHA256SUMS").exists()


def test_resealed_request_substitution_is_rejected(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args)
    cell = output / "credential-capture/proposal-000001"
    event = cell / "event.json"
    document = json.loads(event.read_bytes())
    document["request"]["payload_sha256"] = "c" * 64
    event.chmod(0o600)
    event.write_bytes(_canonical(document))
    event.chmod(0o400)
    marker = cell / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(lifecycle._manifest(cell, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match="request binding"):
        lifecycle.verify_controller_credential_prefix(**args)


def test_replay_refuses_an_exit_from_another_process(tmp_path, monkeypatch):
    captured, frozen, output, args = fixture(tmp_path, monkeypatch)
    record(captured, frozen, args, terminal=True)
    report = finish(captured, frozen, output, args)
    path = output / "task-exit.json"
    value = json.loads(path.read_bytes())
    value["pid"] = 999
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    with pytest.raises(ValueError, match="task exit"):
        lifecycle.verify_controller_credential_lifecycle(**args, expected_manifest_sha256=report["manifest_sha256"])
