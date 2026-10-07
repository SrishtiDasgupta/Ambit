from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_identity_derivation import (
    PilotIdentityDerivationError,
    derive_pilot_identity,
)
from src.ambit.pilot_identity_derivation_cli import main
from src.ambit.pilot_task_ancestry_normalizer import ProcessIdentityKind
from src.ambit.schemas.process_sensor_records import ExecEvent, ProcessEventKind
from src.ambit.storage.json_pilot_process_scope_normalization import (
    read_pilot_process_scope_normalization,
)
from src.ambit.storage.json_pilot_task_ancestry import read_pilot_task_ancestry
from src.ambit.storage.json_pilot_task_process_projection import (
    read_pilot_task_process_projection,
)
from src.ambit.storage.json_pilot_process_parent_reconciliation import (
    read_pilot_process_parent_reconciliation,
)
from src.ambit.pilot_process_parent_reconciliation import (
    ProcessParentSupportStatus,
)
from tests.ambit.test_pilot_process_scope_loader import sealed_tree
from tests.ambit.test_pilot_process_scope_normalizer import (
    JOB_BATCH_ID,
    WORKLOAD_STEP_ID,
    clean_stream,
    event,
)


def _observed(sequence: int, pid: int, cgroup_id: int):
    value = event(sequence, cgroup_id, kind=ProcessEventKind.EXIT)
    return replace(
        value,
        common=replace(value.common, pid=pid, tgid=pid),
        event=replace(value.event, pid=pid),
    )


def _execute(sequence: int, pid: int, cgroup_id: int, filename: bytes):
    value = event(sequence, cgroup_id, kind=ProcessEventKind.EXEC)
    return replace(
        value,
        common=replace(value.common, pid=pid, tgid=pid),
        event=ExecEvent(
            pid=pid, old_pid=pid, filename=filename, filename_truncated=False
        ),
    )


def _fork(sequence: int, parent: int, child: int):
    value = event(sequence, WORKLOAD_STEP_ID, kind=ProcessEventKind.FORK)
    return replace(
        value,
        common=replace(value.common, pid=parent, tgid=parent),
        event=replace(value.event, parent_pid=parent, child_pid=child),
    )


def _tree(tmp_path: Path) -> Path:
    return sealed_tree(
        tmp_path,
        clean_stream(
            _observed(1, 10, JOB_BATCH_ID),
            _execute(2, 11, WORKLOAD_STEP_ID, b"/usr/bin/srun"),
            _fork(3, 11, 12),
            _execute(4, 12, WORKLOAD_STEP_ID, b"/usr/bin/apptainer"),
        ),
    )


def test_one_verified_read_publishes_both_bound_derivations_and_manifest(
    tmp_path: Path,
) -> None:
    root = _tree(tmp_path)
    destination = tmp_path / "identity"

    result = derive_pilot_identity(root, destination)

    assert result.output_directory == destination
    scope = read_pilot_process_scope_normalization(
        destination / "process-scope-normalization.json"
    )
    ancestry = read_pilot_task_ancestry(destination / "task-ancestry.json")
    projection = read_pilot_task_process_projection(
        destination / "task-process-projection.json"
    )
    assert scope.event_count == 4
    assert ancestry.process_stream_sha256 == scope.process_stream_sha256
    assert {item.tgid for item in ancestry.processes} == {10, 11, 12}
    anchors = {
        item.tgid: item
        for item in ancestry.processes
        if item.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
    }
    assert set(anchors) == {10, 11}
    assert anchors[10].canonical_identity.endswith(":10:start:20")
    assert anchors[11].canonical_identity.endswith(":11:start:21")
    assert len(projection.task_vertices) == 3
    assert len(projection.process_vertices) == 3
    assert len(projection.memberships) == 3
    assert len(projection.task_forks) == 1
    assert len(projection.process_spawns) == 1
    assert len(projection.exec_observations) == 2
    assert projection.source_task_ancestry_sha256 == hashlib.sha256(
        (destination / "task-ancestry.json").read_bytes()
    ).hexdigest()

    manifest_path = destination / "identity-derivation-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["schema_version"] == "ambit.pilot-identity-derivation-manifest/v0.1"
    assert manifest["run_id"] == scope.run_id == ancestry.run_id
    assert manifest["source_run_outcome_sha256"] == hashlib.sha256(
        (root / "run-outcome.json").read_bytes()
    ).hexdigest()
    assert manifest["source_process_stream_sha256"] == scope.process_stream_sha256
    assert manifest["cluster_name"] == "white-lion"
    assert manifest["node_name"] == "white-lion-node1"
    assert manifest["job_id"] == 14135
    assert manifest["step_id"] == "14135.0"
    assert manifest["boot_id"] == "22222222-2222-4222-8222-222222222222"
    assert manifest["verified_anchor_count"] == 2
    assert manifest["artifacts"] == [
        {
            "name": name,
            "sha256": hashlib.sha256((destination / name).read_bytes()).hexdigest(),
            "size_bytes": (destination / name).stat().st_size,
        }
        for name in (
            "process-scope-normalization.json",
            "task-ancestry.json",
            "task-process-projection.json",
        )
    ]
    assert (destination.stat().st_mode & 0o777) == 0o700
    assert all(
        (path.stat().st_mode & 0o777) == 0o600
        for path in destination.iterdir()
    )


def test_existing_destination_is_never_replaced(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    destination = tmp_path / "identity"
    destination.mkdir()
    marker = destination / "keep"
    marker.write_text("unchanged")

    with pytest.raises(FileExistsError):
        derive_pilot_identity(root, destination)

    assert marker.read_text() == "unchanged"


def test_v02_parent_evidence_strengthens_existing_roots_without_duplicates(
    tmp_path: Path,
) -> None:
    root = sealed_tree(
        tmp_path,
        clean_stream(
            _observed(1, 90, 90_090),
            _observed(2, 10, JOB_BATCH_ID),
            _observed(3, 91, 91_091),
            _observed(4, 11, WORKLOAD_STEP_ID),
        ),
        with_parents=True,
    )
    destination = tmp_path / "identity-parent-aware"

    result = derive_pilot_identity(root, destination)

    assert len(result.ancestry.processes) == 4
    assert {item.tgid for item in result.ancestry.processes} == {10, 11, 90, 91}
    assert all(
        item.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
        for item in result.ancestry.processes
    )
    assert len(result.ancestry.verified_parent_links) == 2
    assert len(result.projection.process_vertices) == 4
    assert result.projection.process_spawns == ()
    assert len(result.projection.verified_parent_links) == 2
    assert all(
        item.endpoint_binding_status.value == "confirmed"
        for item in result.projection.verified_parent_links
    )
    assert read_pilot_task_ancestry(
        destination / "task-ancestry.json"
    ) == result.ancestry
    assert read_pilot_task_process_projection(
        destination / "task-process-projection.json"
    ) == result.projection
    manifest = json.loads(
        (destination / "identity-derivation-manifest.json").read_bytes()
    )
    assert manifest["schema_version"] == (
        "ambit.pilot-identity-derivation-manifest/v0.3"
    )
    assert manifest["verified_anchor_count"] == 4
    assert manifest["verified_parent_link_count"] == 2
    assert result.parent_reconciliation is not None
    reconciliation = read_pilot_process_parent_reconciliation(
        destination / "process-parent-reconciliation.json"
    )
    assert reconciliation == result.parent_reconciliation
    assert len(reconciliation.relationships) == 2
    assert {
        item.support_status for item in reconciliation.relationships
    } == {
        ProcessParentSupportStatus.SNAPSHOT_ONLY,
    }
    assert manifest["artifacts"][-1]["name"] == (
        "process-parent-reconciliation.json"
    )


def test_changed_sealed_evidence_produces_no_final_or_partial_output(
    tmp_path: Path,
) -> None:
    root = _tree(tmp_path)
    destination = tmp_path / "identity"
    changed = root / "collector-terminal/process.jsonl"
    changed.write_bytes(changed.read_bytes() + b" ")

    with pytest.raises(PilotIdentityDerivationError, match="evidence"):
        derive_pilot_identity(root, destination)

    assert not destination.exists()
    assert not list(tmp_path.glob(".identity.*.partial"))


def test_cli_uses_the_composed_path_and_prints_a_short_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _tree(tmp_path)
    destination = tmp_path / "identity"

    assert main([str(root), str(destination)]) == 0

    assert capsys.readouterr().out.splitlines() == [
        f"output={destination}",
        "events=4",
        "tasks=3",
        "processes=3",
        "verified-anchors=2",
        "graph-process-candidates=3",
        "task-forks=1",
        "process-spawns=1",
        "verified-parent-links=0",
        "exec-observations=2",
    ]
