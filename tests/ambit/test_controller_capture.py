from __future__ import annotations

import os
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from src.ambit.controller_capture import ControllerCaptureStore, ControllerProcessObservation
from src.ambit.schemas.state_change_records import WorkflowStageV02
from tests.ambit.test_production_native_run_registry import plan, registry


def subject(*, pid: int = 1234, ticks: int = 4242) -> ControllerProcessObservation:
    suffix = ["S"] + ["0"] * 18 + [str(ticks)] + ["0"] * 5
    return ControllerProcessObservation(
        source_host="login-a", boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        proc_stat=f"{pid} (controller with spaces) {' '.join(suffix)}\n".encode(),
        proc_status=(f"Pid:\t{pid}\nTgid:\t{pid}\nUid:\t39200065\t39200065\t39200065\t39200065\n"
                     "Gid:\t39200065\t39200065\t39200065\t39200065\n").encode(),
        proc_cgroup=b"0::/ambit/controller-a\n", cgroup_id=42, executable_sha256="a" * 64,
    )


def store(tmp_path: Path):
    frozen = replace(plan(run_id="controller-a"), task_id="task:controller-neutral")
    registered = registry(tmp_path)
    registered.register(frozen)
    root = tmp_path / "capture"
    root.mkdir(mode=0o700)
    clock = iter(range(10, 1000, 10))
    return ControllerCaptureStore(root=root, registry=registered, trusted_uid=os.getuid(),
                                  monotonic_ns=lambda: next(clock), wall_clock_utc=lambda: frozen.created_at_utc), frozen


def test_only_trusted_enrollment_and_exact_process_lifetime_can_write_proposals(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    with pytest.raises(ValueError, match="trusted enrollment"):
        captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid + 1)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid())
    request = {"sequence": 1, "stage": "prepare", "kind": "begin-tool", "payload_sha256": "b" * 64}
    result = captured.record(run_id=frozen.run_id, request=request, peer_pid=1234,
                             peer_uid=39200065, subject=subject())
    assert result["evidence_kind"] == "proposed"
    assert result["clock_domain_id"] == "linux-boottime:" + subject().boot_id
    assert captured.record(run_id=frozen.run_id, request=request, peer_pid=1234,
                           peer_uid=39200065, subject=subject()) == result
    with pytest.raises(ValueError, match="process lifetime"):
        captured.record(run_id=frozen.run_id, request={**request, "sequence": 2},
                         peer_pid=1234, peer_uid=39200065, subject=subject(ticks=4243))
    with pytest.raises(ValueError, match="process lifetime"):
        captured.record(run_id=frozen.run_id, request={**request, "sequence": 2},
                         peer_pid=1235, peer_uid=39200065, subject=subject(pid=1235))


def test_sealed_phase_capture_replays_as_proposals_without_promoting_platform_state(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid())
    for index, (stage, kind) in enumerate((("prepare", "begin-tool"), ("prepare", "end-tool"),
                                          ("submit-or-launch", "begin-tool"), ("terminal-success", "terminal")), 1):
        captured.record(run_id=frozen.run_id,
                         request={"sequence": index, "stage": stage, "kind": kind, "payload_sha256": "b" * 64},
                         peer_pid=1234, peer_uid=39200065, subject=subject())
    replayed = captured.verify(frozen.run_id)
    assert replayed["record_count"] == 4
    assert replayed["workflow_state"] == "proposals-only"
    proposals = captured.proposals(frozen.run_id)
    assert [value.new_state for value in proposals] == [WorkflowStageV02.PREPARE,
             WorkflowStageV02.SUBMIT_OR_LAUNCH, WorkflowStageV02.TERMINAL_SUCCESS]
    assert all(value.evidence_kind.value == "proposed" for value in proposals)
    with pytest.raises(ValueError, match="sealed"):
        captured.record(run_id=frozen.run_id,
                         request={"sequence": 5, "stage": "execute", "kind": "begin-tool", "payload_sha256": "b" * 64},
                         peer_pid=1234, peer_uid=39200065, subject=subject())


def test_capture_rejects_cross_host_scope_changes_and_changed_committed_request(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid())
    request = {"sequence": 1, "stage": "prepare", "kind": "begin-tool", "payload_sha256": "b" * 64}
    captured.record(run_id=frozen.run_id, request=request, peer_pid=1234, peer_uid=39200065, subject=subject())
    with pytest.raises(ValueError, match="sequence"):
        captured.record(run_id=frozen.run_id, request={**request, "payload_sha256": "c" * 64},
                         peer_pid=1234, peer_uid=39200065, subject=subject())
    for changed in (replace(subject(), source_host="another-host"), replace(subject(), cgroup_id=43)):
        with pytest.raises(ValueError, match="process lifetime"):
            captured.record(run_id=frozen.run_id, request={**request, "sequence": 2},
                             peer_pid=1234, peer_uid=39200065, subject=changed)


def test_new_enrollment_cannot_be_attached_to_an_expired_run(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured._wall_clock = lambda: frozen.expires_at_utc + timedelta(seconds=1)
    with pytest.raises(ValueError, match="registration window"):
        captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    assert not (captured.root / frozen.run_id).exists()


def test_manifest_consistent_edit_cannot_promote_a_proposal_to_observed_truth(tmp_path: Path) -> None:
    captured, frozen = store(tmp_path)
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=captured.trusted_uid)
    captured.record(run_id=frozen.run_id,
                     request={"sequence": 1, "stage": "terminal-success", "kind": "terminal", "payload_sha256": "b" * 64},
                     peer_pid=1234, peer_uid=39200065, subject=subject())
    root = captured.root / frozen.run_id
    journal = root / "phase-journal.jsonl"
    journal.chmod(0o600)
    journal.write_bytes(journal.read_bytes().replace(b'"evidence_kind":"proposed"', b'"evidence_kind":"observed"'))
    journal.chmod(0o400)
    manifest = root / "SHA256SUMS"
    manifest.chmod(0o600)
    manifest.write_bytes(captured._manifest(root))
    manifest.chmod(0o400)
    with pytest.raises(ValueError, match="journal chain"):
        captured.verify(frozen.run_id)
