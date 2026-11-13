from __future__ import annotations

import json
import hashlib
import base64
from pathlib import Path

import pytest

from src.ambit.lammps_experiment_epoch_admission import (
    LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES,
    LammpsExperimentEpochAdmissionError,
    adapt_lammps_experiment_epoch,
)
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
)
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from tests.ambit.test_compatibility_manifest import manifest


TASK_ID = "task:lammps-lj-recovery:v2"


def _json(**values: object) -> bytes:
    return (
        json.dumps(values, allow_nan=False, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode()


def _controller(*, retry_count: int) -> dict[str, object]:
    return {
        "disposition": "succeeded",
        "final_stage": "terminal-success",
        "reason": "controller-succeeded",
        "submission_count": retry_count + 1,
        "retry_count": retry_count,
        "verification": "pass",
    }


def _agent(*, retry_count: int) -> dict[str, object]:
    return {
        **_controller(retry_count=retry_count),
        "reason": "agent-succeeded",
        "provider": "blablador",
        "model_id": "02 - Qwen3.8-Flash-Next-NVFP4, general purpose large model",
        "input_tokens": 100,
        "output_tokens": 10,
    }


def _bound_controller_receipt(
    role: str,
    qualification: bytes,
    *,
    record_count: int,
) -> bytes:
    root = Path(__file__).resolve().parents[2]
    controller_verifier = (
        "lammps_deterministic_controller.py"
        if role.startswith("deterministic-")
        or role == "controller-authority-negative"
        else "lammps_agent_controller_package.py"
    )
    implementation_paths = {
        "binding": root / "src/ambit/lammps_controller_evidence_binding.py",
        "admission-adapter": root
        / "src/ambit/lammps_experiment_epoch_admission.py",
        "preservation-verifier": root
        / "src/ambit/production_evidence_preservation.py",
        "controller-package-verifier": root / "src/ambit" / controller_verifier,
    }
    manifest = (
        hashlib.sha256(qualification).hexdigest()
        + "  qualification.json\n"
    ).encode("ascii")
    qualification_document = json.loads(qualification)
    if role == "deterministic-controller":
        expected_records = [
            qualification_document["controller_manifests"]["nominal"],
            qualification_document["controller_manifests"]["fault_recovery"],
        ]
    elif role == "controller-authority-negative":
        expected_records = [
            qualification_document["controller_manifests"]["nominal"]
        ]
    elif role == "deterministic-concurrency":
        expected_records = qualification_document["concurrency"][
            "controller_manifests"
        ]
    elif role == "agent-concurrency":
        expected_records = [
            qualification_document["controller_manifest_sha256"],
            *qualification_document["concurrency"]["controller_manifests"],
        ]
    else:
        expected_records = [
            qualification_document["controller_manifest_sha256"]
        ]
    assert len(expected_records) == record_count
    return _json(
        schema_version="ambit.lammps-controller-evidence-binding/v0.1",
        role=role,
        qualification_payload_base64=base64.b64encode(qualification).decode("ascii"),
        qualification_payload_sha256=hashlib.sha256(qualification).hexdigest(),
        qualification_manifest_base64=base64.b64encode(manifest).decode("ascii"),
        qualification_manifest_sha256=hashlib.sha256(manifest).hexdigest(),
        qualification_preservation_source_manifest_sha256=hashlib.sha256(
            manifest
        ).hexdigest(),
        qualification_preservation_archive_sha256="e" * 64,
        qualification_preservation_manifest_sha256="f" * 64,
        controller_records=[
            {
                "source_manifest_sha256": expected,
                "preservation_source_manifest_sha256": expected,
                "preservation_archive_sha256": f"{index + 10:064x}",
                "preservation_manifest_sha256": f"{index + 20:064x}",
            }
            for index, expected in enumerate(expected_records)
        ],
        implementation_sha256s={
            label: hashlib.sha256(path.read_bytes()).hexdigest()
            for label, path in implementation_paths.items()
        },
        verification="pass",
    )


def _complete_evidence() -> tuple[str, dict[str, bytes]]:
    compatibility = manifest("lammps-epoch-source")
    epoch = compatibility.compatibility_epoch_id
    evidence = {
        "admission-adapter": (
            Path(__file__).resolve().parents[2]
            / "src/ambit/lammps_experiment_epoch_admission.py"
        ).read_bytes(),
        "admission-package": (
            Path(__file__).resolve().parents[2]
            / "src/ambit/lammps_experiment_epoch_admission_package.py"
        ).read_bytes(),
        "admission-cli": (
            Path(__file__).resolve().parents[2]
            / "src/ambit/lammps_experiment_epoch_admission_cli.py"
        ).read_bytes(),
        "readiness-package": (
            Path(__file__).resolve().parents[2]
            / "src/ambit/experiment_readiness_package.py"
        ).read_bytes(),
        "compatibility-manifest": encode_compatibility_manifest(compatibility),
        "task-fixture": _json(
            schema_version="ambit.lammps-task-fixture-qualification/v0.2",
            task_id=TASK_ID,
            status="fixture-qualified-not-admitted",
            task_contract_sha256="1" * 64,
            input_sha256="2" * 64,
            oracle_sha256="3" * 64,
            qualification_manifest_sha256="4" * 64,
            verification="pass",
        ),
        "mpi-runtime": _json(
            schema_version="ambit.lammps-mpi-runtime-qualification/v0.2",
            task_candidate_id=TASK_ID,
            status="interoperability-qualified-not-admitted",
            image_sha256="5" * 64,
            build_provenance_sha256="6" * 64,
            qualification_manifest_sha256="7" * 64,
            verification="pass",
        ),
        "deterministic-controller": _json(
            schema_version="ambit.lammps-deterministic-controller-qualification/v0.1",
            task_id=TASK_ID,
            status="controller-qualified-not-admitted",
            nominal=_controller(retry_count=0),
            fault_recovery=_controller(retry_count=1),
            controller_manifests={"nominal": "8" * 64, "fault_recovery": "9" * 64},
            scientific_manifests={"nominal": "a" * 64, "fault_recovery": "b" * 64},
            verification="pass",
        ),
        "controller-authority-negative": _json(
            schema_version="ambit.lammps-deterministic-controller-qualification/v0.2",
            task_id=TASK_ID,
            status="controller-authority-negative-qualified-not-admitted",
            negative_authority={
                "denied_calls": [
                    {
                        "tool": "observe_attempt",
                        "reason": "attempt-not-bound-to-run",
                    },
                    {
                        "tool": "submit_attempt",
                        "reason": "tool-not-admitted-in-stage",
                    },
                    {
                        "tool": "read_artifact",
                        "reason": "artifact-not-declared",
                    },
                    {
                        "tool": "observe_attempt",
                        "reason": "tool-not-admitted-in-stage",
                    },
                ]
            },
            controller_manifests={"nominal": "8" * 64, "fault_recovery": "9" * 64},
            scientific_manifests={"nominal": "a" * 64, "fault_recovery": "b" * 64},
            verification="pass",
        ),
        "deterministic-concurrency": _json(
            schema_version="ambit.lammps-deterministic-controller-qualification/v0.4",
            task_id=TASK_ID,
            status="controller-concurrency-qualified-not-admitted",
            concurrency={
                "attempt_ids": [
                    "slurm-job:white-lion:1",
                    "slurm-job:white-lion:2",
                ],
                "runs": [
                    _controller(retry_count=0),
                    _controller(retry_count=0),
                ],
                "controller_manifests": ["c" * 64, "d" * 64],
                "scientific_manifests": ["e" * 64, "f" * 64],
                "overlap_snapshot_sha256": "1" * 64,
                "runuser_sha256": "2" * 64,
                "squeue_sha256": "3" * 64,
            },
            verification="pass",
        ),
        "agent-nominal": _json(
            schema_version="ambit.lammps-agent-controller-qualification/v0.2",
            task_id=TASK_ID,
            status="agent-controller-transport-qualified-not-admitted",
            controller=_agent(retry_count=0),
            controller_manifest_sha256="4" * 64,
            interruption_checkpoint_sequence=0,
            interruption_exit_code=None,
            verification="pass",
        ),
        "agent-recovery": _json(
            schema_version="ambit.lammps-agent-controller-qualification/v0.2",
            task_id=TASK_ID,
            status="agent-controller-transport-qualified-not-admitted",
            controller=_agent(retry_count=1),
            controller_manifest_sha256="5" * 64,
            interruption_checkpoint_sequence=0,
            interruption_exit_code=None,
            verification="pass",
        ),
        "agent-interruption": _json(
            schema_version="ambit.lammps-agent-controller-qualification/v0.2",
            task_id=TASK_ID,
            status="agent-controller-interruption-qualified-not-admitted",
            controller=_agent(retry_count=0),
            controller_manifest_sha256="6" * 64,
            interruption_checkpoint_sequence=2,
            interruption_exit_code=-9,
            verification="pass",
        ),
        "agent-concurrency": _json(
            schema_version="ambit.lammps-agent-controller-qualification/v0.3",
            task_id=TASK_ID,
            status="agent-controller-concurrency-qualified-not-admitted",
            controller=_agent(retry_count=0),
            controller_manifest_sha256="7" * 64,
            concurrency={
                "attempt_ids": [
                    "slurm-job:white-lion:3",
                    "slurm-job:white-lion:4",
                ],
                "runs": [_agent(retry_count=0), _agent(retry_count=0)],
                "controller_manifests": ["8" * 64, "9" * 64],
                "overlap_snapshot_sha256": "a" * 64,
                "runuser_sha256": "b" * 64,
                "squeue_sha256": "c" * 64,
            },
            verification="pass",
        ),
        "portable-verification": _json(
            schema_version="ambit.lammps-portable-verification/v0.1",
            task_id=TASK_ID,
            status="portable-verified",
            passed=3502,
            failed=0,
            skipped=92,
            test_manifest_sha256="c" * 64,
            verification="pass",
        ),
        "native-lifecycle": _json(
            schema_version="ambit.lammps-native-lifecycle-qualification/v0.1",
            task_id=TASK_ID,
            compatibility_epoch=epoch,
            status="native-lifecycle-qualified",
            qualification_manifest_sha256="d" * 64,
            release_provenance_sha256="e" * 64,
            allocation_report_sha256s=["f" * 64, "1" * 64],
            verification="pass",
        ),
        "preservation-index": _json(
            schema_version="ambit.lammps-evidence-preservation-index/v0.1",
            task_id=TASK_ID,
            status="preservation-complete",
            source_manifest_sha256s=["a" * 64, "b" * 64],
            archive_sha256s=["2" * 64, "3" * 64],
            verification="pass",
        ),
        "authority-measurement": _json(
            schema_version="ambit.lammps-authority-measurement-qualification/v0.2",
            task_id=TASK_ID,
            compatibility_epoch=epoch,
            status="authority-measurement-qualified",
            measurement_manifest_sha256="4" * 64,
            task_authority_manifest_sha256="5" * 64,
            reachability_manifest_sha256="6" * 64,
            utility_manifest_sha256="7" * 64,
            verification="pass",
        ),
        "operations-readiness": _json(
            schema_version=(
                "ambit.production-negative-acceptance-readiness-binding/v0.1"
            ),
            compatibility_epoch=epoch,
            source_manifest_sha256="8" * 64,
            artifact={
                "artifact_id": "negative-acceptance",
                "schema_version": "ambit.production-negative-acceptance/v0.1",
                "sha256": "9" * 64,
            },
            assessment={
                "gate": "g10-operations",
                "disposition": "pass",
                "evidence_artifact_ids": ["negative-acceptance"],
                "blocker_codes": [],
            },
        ),
    }
    record_counts = {
        "deterministic-controller": 2,
        "controller-authority-negative": 1,
        "deterministic-concurrency": 2,
        "agent-nominal": 1,
        "agent-recovery": 1,
        "agent-interruption": 1,
        "agent-concurrency": 3,
    }
    for role, record_count in record_counts.items():
        evidence[role] = _bound_controller_receipt(
            role,
            evidence[role],
            record_count=record_count,
        )
    assert set(evidence) == set(LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES)
    return epoch, evidence


def test_complete_exact_evidence_adapts_to_experiment_ready() -> None:
    compatibility_epoch, evidence = _complete_evidence()

    value = adapt_lammps_experiment_epoch(
        epoch_id="lammps-experiment-epoch-20261102-001",
        compatibility_epoch=compatibility_epoch,
        evidence_payloads=evidence,
    )

    assert all(
        item.disposition is ExperimentReadinessGateDisposition.PASS
        for item in value.assessments
    )
    assert len(value.artifacts) == len(LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES)


def test_missing_measurement_and_lifecycle_remain_explicit_blockers() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    del evidence["authority-measurement"]
    del evidence["native-lifecycle"]

    value = adapt_lammps_experiment_epoch(
        epoch_id="lammps-experiment-epoch-20261102-002",
        compatibility_epoch=compatibility_epoch,
        evidence_payloads=evidence,
    )
    by_gate = {item.gate: item for item in value.assessments}

    assert by_gate[ExperimentReadinessGate.G6_LIFECYCLE].disposition is (
        ExperimentReadinessGateDisposition.BLOCKED
    )
    assert by_gate[ExperimentReadinessGate.G9_INTERPRETATION].blocker_codes == (
        "g9-interpretation-missing-authority-measurement",
    )


def test_legacy_v1_fixture_cannot_authorize_v2_epoch() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    evidence["task-fixture"] = _json(
        schema_version="ambit.lammps-task-fixture-qualification/v0.1",
        task_id="task:lammps-lj-recovery:v1",
        status="fixture-qualified-not-admitted",
        verification="pass",
    )

    with pytest.raises(LammpsExperimentEpochAdmissionError, match="task-fixture"):
        adapt_lammps_experiment_epoch(
            epoch_id="lammps-experiment-epoch-20261102-003",
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=evidence,
        )


def test_rejects_false_agent_concurrency_claim() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    false_qualification = _json(
        schema_version="ambit.lammps-agent-controller-qualification/v0.3",
        task_id=TASK_ID,
        status="agent-controller-concurrency-qualified-not-admitted",
        controller=_agent(retry_count=0),
        controller_manifest_sha256="7" * 64,
        concurrency={
            "attempt_ids": ["slurm-job:white-lion:3", "slurm-job:white-lion:3"],
            "runs": [_agent(retry_count=0), _agent(retry_count=0)],
            "controller_manifests": ["8" * 64, "9" * 64],
            "overlap_snapshot_sha256": "a" * 64,
            "runuser_sha256": "b" * 64,
            "squeue_sha256": "c" * 64,
        },
        verification="pass",
    )
    evidence["agent-concurrency"] = _bound_controller_receipt(
        "agent-concurrency",
        false_qualification,
        record_count=3,
    )

    with pytest.raises(LammpsExperimentEpochAdmissionError, match="agent-concurrency"):
        adapt_lammps_experiment_epoch(
            epoch_id="lammps-experiment-epoch-20261102-004",
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=evidence,
        )


def test_rejects_raw_controller_qualification_without_binding() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    receipt = json.loads(evidence["agent-nominal"])
    evidence["agent-nominal"] = base64.b64decode(
        receipt["qualification_payload_base64"]
    )

    with pytest.raises(
        LammpsExperimentEpochAdmissionError,
        match="agent-nominal admission binding",
    ):
        adapt_lammps_experiment_epoch(
            epoch_id="lammps-experiment-epoch-20261102-003",
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=evidence,
        )


def test_rejects_controller_record_not_named_by_qualification() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    receipt = json.loads(evidence["agent-nominal"])
    receipt["controller_records"][0]["source_manifest_sha256"] = "0" * 64
    receipt["controller_records"][0][
        "preservation_source_manifest_sha256"
    ] = "0" * 64
    evidence["agent-nominal"] = (
        json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()

    with pytest.raises(
        LammpsExperimentEpochAdmissionError,
        match="controller records disagree",
    ):
        adapt_lammps_experiment_epoch(
            epoch_id="lammps-experiment-epoch-20261102-004",
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=evidence,
        )


def test_accepts_exact_v01_agent_nominal_without_interruption_fields() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    receipt = json.loads(evidence["agent-nominal"])
    qualification = json.loads(
        base64.b64decode(receipt["qualification_payload_base64"])
    )
    qualification["schema_version"] = (
        "ambit.lammps-agent-controller-qualification/v0.1"
    )
    qualification["interruption_checkpoint_sequence"] = None
    qualification["interruption_exit_code"] = None
    evidence["agent-nominal"] = _bound_controller_receipt(
        "agent-nominal",
        _json(**qualification),
        record_count=1,
    )

    value = adapt_lammps_experiment_epoch(
        epoch_id="lammps-experiment-epoch-20261102-006",
        compatibility_epoch=compatibility_epoch,
        evidence_payloads=evidence,
    )

    assert all(
        assessment.disposition is ExperimentReadinessGateDisposition.PASS
        for assessment in value.assessments
    )


def test_rejects_shallow_native_lifecycle_receipt() -> None:
    compatibility_epoch, evidence = _complete_evidence()
    evidence["native-lifecycle"] = _json(
        schema_version="ambit.lammps-native-lifecycle-qualification/v0.1",
        task_id=TASK_ID,
        compatibility_epoch=compatibility_epoch,
        status="native-lifecycle-qualified",
        verification="pass",
    )

    with pytest.raises(
        LammpsExperimentEpochAdmissionError,
        match="qualification_manifest_sha256",
    ):
        adapt_lammps_experiment_epoch(
            epoch_id="lammps-experiment-epoch-20261102-005",
            compatibility_epoch=compatibility_epoch,
            evidence_payloads=evidence,
        )
