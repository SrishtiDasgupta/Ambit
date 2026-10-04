from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.slurm_normalized_snapshot import (
    SlurmStepKind,
)
from src.ambit.schemas.slurm_snapshot import (
    SlurmSnapshotKind,
    SlurmSnapshotRequest,
)
from src.ambit.slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmSnapshotCollectorConfiguration,
    collect_slurm_snapshot,
)
from src.ambit.slurm_snapshot_normalizer import (
    SlurmNormalizationError,
    SlurmNormalizationFailure,
    normalize_slurm_snapshot,
)


NOW = datetime(2026, 10, 4, 12, tzinfo=timezone.utc)


class Clock:
    def __init__(self) -> None:
        self.value = NOW

    def __call__(self) -> datetime:
        current = self.value
        self.value += timedelta(microseconds=1)
        return current


@dataclass
class Runner:
    payload: bytes

    def __call__(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        return SlurmCommandResult(0, self.payload, b"")


def wrapped(number: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": number}


def meta(command: str) -> dict[str, object]:
    return {
        "plugin": {"data_parser": "data_parser/v0.0.43"},
        "command": ["show", command],
        "slurm": {"release": "25.05.3", "cluster": "white-lion"},
    }


def encode(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


def collect(
    root: Path,
    kind: SlurmSnapshotKind,
    payload: object,
    *,
    snapshot_id: str,
    step_id: str | None = None,
) -> Path:
    return collect_slurm_snapshot(
        root=root,
        request=SlurmSnapshotRequest(
            snapshot_id=snapshot_id,
            run_id="run-001",
            kind=kind,
            cluster_name="white-lion",
            job_id=14121,
            step_id=step_id,
        ),
        configuration=SlurmSnapshotCollectorConfiguration(
            scontrol_path=Path("/usr/bin/scontrol"),
            sacct_path=Path("/usr/bin/sacct"),
            slurm_version="slurm 25.05.3",
            collector_host="white-lion-login",
            timeout_seconds=10,
        ),
        runner=Runner(encode(payload)),
        clock=Clock(),
    )


def scontrol_job_payload(*, release: str = "25.05.3") -> dict[str, object]:
    source_meta = meta("job")
    source_meta["slurm"]["release"] = release  # type: ignore[index]
    return {
        "meta": source_meta,
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": 14121,
                "name": "ambit-identity-pilot",
                "job_state": ["RUNNING"],
                "partition": "batch",
                "nodes": "white-lion-node3",
                "batch_host": "white-lion-node3",
                "node_count": wrapped(1),
                "tasks": wrapped(1),
                "cpus": wrapped(1),
                "submit_time": wrapped(1791108470),
                "start_time": wrapped(1791108471),
                # These are deliberately present but must not become final facts.
                "end_time": wrapped(1791108590),
                "exit_code": {
                    "status": ["SUCCESS"],
                    "return_code": wrapped(0),
                    "signal": {"id": wrapped(0), "name": ""},
                },
                "unknown_future_field": {"preserved_only_in_raw": True},
            }
        ],
        "errors": [],
        "warnings": [],
    }


def test_live_job_normalizes_identity_and_non_final_facts(tmp_path: Path) -> None:
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_JOB,
        scontrol_job_payload(),
        snapshot_id="live-job",
    )

    result = normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)

    assert result.snapshot_id == "live-job"
    assert result.slurm_release == "25.05.3"
    assert result.data_parser == "data_parser/v0.0.43"
    assert result.job is not None
    assert result.job.identity.locator.cluster_name == "white-lion"
    assert result.job.identity.locator.job_id == 14121
    assert result.job.identity.submission_time_epoch_seconds == 1791108470
    assert result.job.native_states == ("RUNNING",)
    assert result.job.node_expression == "white-lion-node3"
    assert result.job.batch_host == "white-lion-node3"
    assert result.job.declared_node_count == 1
    assert result.job.task_count == result.job.cpu_count == 1
    assert result.job.start_time_epoch_seconds == 1791108471
    assert result.job.exit_observation is None
    assert result.steps == ()


def test_live_step_retains_parent_locator_and_reported_srun_locator(
    tmp_path: Path,
) -> None:
    payload = {
        "meta": meta("step"),
        "steps": [
            {
                "cluster": "white-lion",
                "id": "14121.0",
                "name": "sh",
                "state": ["RUNNING"],
                "partition": "batch",
                "nodes": "white-lion-node3",
                "number_tasks": 1,
                "number_cpus": 1,
                "srun": {"host": "white-lion-node3", "pid": 18901},
                "time": {"start": wrapped(1791108471)},
                "container": "",
                "container_id": "",
            }
        ],
        "errors": [],
        "warnings": [
            {"description": "Dumping placeholder for null", "source": ""}
        ],
    }
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_STEP,
        payload,
        snapshot_id="live-step",
        step_id="0",
    )

    result = normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)

    assert result.job is None
    assert len(result.steps) == 1
    step = result.steps[0]
    assert step.parent_job_locator.cluster_name == "white-lion"
    assert step.parent_job_locator.job_id == 14121
    assert step.step_id == "14121.0"
    assert step.step_component == "0"
    assert step.step_kind is SlurmStepKind.NUMERIC
    assert step.native_states == ("RUNNING",)
    assert step.node_expression == "white-lion-node3"
    assert step.node_names == ()
    assert step.reported_srun_locator is not None
    assert step.reported_srun_locator.host == "white-lion-node3"
    assert step.reported_srun_locator.pid == 18901
    assert step.exit_observation is None
    assert tuple(message.description for message in result.warnings) == (
        "Dumping placeholder for null",
    )


def exit_value() -> dict[str, object]:
    return {
        "status": ["SUCCESS"],
        "return_code": wrapped(0),
        "signal": {
            "id": {"set": False, "infinite": False, "number": 0},
            "name": "",
        },
    }


def accounting_step(step_id: str, name: str) -> dict[str, object]:
    return {
        "step": {"id": step_id, "name": name},
        "state": ["COMPLETED"],
        "nodes": {
            "count": 1,
            "range": "white-lion-node3",
            "list": ["white-lion-node3"],
        },
        "tasks": {"count": 1},
        "time": {"start": wrapped(1791108471)},
        "exit_code": exit_value(),
    }


def test_final_accounting_normalizes_job_and_every_nested_step(
    tmp_path: Path,
) -> None:
    payload = {
        "meta": meta("sacct"),
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": 14121,
                "name": "ambit-identity-pilot",
                "state": {"current": ["COMPLETED"], "reason": "None"},
                "partition": "batch",
                "nodes": "white-lion-node3",
                "allocation_nodes": 1,
                "time": {
                    "submission": 1791108470,
                    "start": 1791108471,
                    "end": 1791108491,
                },
                "exit_code": exit_value(),
                "steps": [
                    accounting_step("14121.batch", "batch"),
                    accounting_step("14121.0", "sh"),
                ],
            }
        ],
        "errors": [],
        "warnings": [],
    }
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.FINAL_ACCOUNTING,
        payload,
        snapshot_id="accounting",
    )

    result = normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)

    assert result.job is not None
    assert result.job.native_states == ("COMPLETED",)
    assert result.job.exit_observation is not None
    assert result.job.exit_observation.return_code == 0
    assert tuple(step.step_id for step in result.steps) == (
        "14121.batch",
        "14121.0",
    )
    assert tuple(step.step_kind for step in result.steps) == (
        SlurmStepKind.BATCH,
        SlurmStepKind.NUMERIC,
    )
    assert all(step.node_names == ("white-lion-node3",) for step in result.steps)
    assert all(step.exit_observation is not None for step in result.steps)
    assert all(step.reported_srun_locator is None for step in result.steps)


def test_final_job_uses_job_shape_but_does_not_claim_accounting_exit(
    tmp_path: Path,
) -> None:
    payload = scontrol_job_payload()
    payload["jobs"][0]["job_state"] = ["COMPLETED"]  # type: ignore[index]
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.FINAL_JOB,
        payload,
        snapshot_id="final-job",
    )

    result = normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)

    assert result.job is not None
    assert result.job.native_states == ("COMPLETED",)
    assert result.job.exit_observation is None


def test_empty_snapshot_is_not_normalizable(tmp_path: Path) -> None:
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_STEP,
        {"meta": meta("step"), "steps": [], "errors": [], "warnings": []},
        snapshot_id="empty-step",
        step_id="0",
    )

    with pytest.raises(SlurmNormalizationError) as raised:
        normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)
    assert raised.value.failure is SlurmNormalizationFailure.SNAPSHOT_NOT_MATCHED


def test_raw_digest_is_rechecked_before_parsing(tmp_path: Path) -> None:
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_JOB,
        scontrol_job_payload(),
        snapshot_id="tampered",
    )
    (snapshot / "stdout.json").write_bytes(b"{}\n")

    with pytest.raises(SlurmNormalizationError) as raised:
        normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)
    assert raised.value.failure is SlurmNormalizationFailure.RAW_INTEGRITY_FAILED


def test_unknown_slurm_release_is_rejected(tmp_path: Path) -> None:
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_JOB,
        scontrol_job_payload(release="26.01.0"),
        snapshot_id="future-version",
    )

    with pytest.raises(SlurmNormalizationError) as raised:
        normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)
    assert raised.value.failure is SlurmNormalizationFailure.UNSUPPORTED_SOURCE


def test_malformed_required_native_field_is_rejected(tmp_path: Path) -> None:
    payload = scontrol_job_payload()
    payload["jobs"][0]["submit_time"] = {  # type: ignore[index]
        "set": False,
        "infinite": False,
        "number": 0,
    }
    snapshot = collect(
        tmp_path,
        SlurmSnapshotKind.LIVE_JOB,
        payload,
        snapshot_id="malformed",
    )

    with pytest.raises(SlurmNormalizationError) as raised:
        normalize_slurm_snapshot(snapshot, normalized_at_utc=NOW)
    assert raised.value.failure is SlurmNormalizationFailure.MALFORMED_SOURCE
