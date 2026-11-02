"""Fail-closed LAMMPS evidence adapter for one experiment-readiness epoch."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping

from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
)
from .storage.json_compatibility_manifest import (
    CompatibilityManifestDecodeError,
    decode_compatibility_manifest,
)


LAMMPS_EXPERIMENT_EPOCH_TASK_ID = "task:lammps-lj-recovery:v2"
LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES = (
    "admission-adapter",
    "admission-package",
    "admission-cli",
    "readiness-package",
    "compatibility-manifest",
    "task-fixture",
    "mpi-runtime",
    "deterministic-controller",
    "controller-authority-negative",
    "deterministic-concurrency",
    "agent-nominal",
    "agent-recovery",
    "agent-interruption",
    "agent-concurrency",
    "portable-verification",
    "native-lifecycle",
    "preservation-index",
    "authority-measurement",
    "operations-readiness",
)

_EPOCH_ID = re.compile(r"^lammps-experiment-epoch-[0-9]{8}-[0-9]{3}$")
_COMPATIBILITY_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ATTEMPT_ID = re.compile(
    r"^slurm-job:[a-z0-9][a-z0-9._-]*:[1-9][0-9]*$"
)
_QWEN_MODEL = "02 - Qwen3.8-Flash-Next-NVFP4, general purpose large model"

_GATE_ROLES: dict[ExperimentReadinessGate, tuple[str, ...]] = {
    ExperimentReadinessGate.G1_SEMANTICS: ("task-fixture",),
    ExperimentReadinessGate.G2_IMPLEMENTATION: (
        "admission-adapter",
        "admission-package",
        "admission-cli",
        "readiness-package",
        "deterministic-controller",
        "agent-nominal",
    ),
    ExperimentReadinessGate.G3_PORTABLE_VERIFICATION: (
        "portable-verification",
    ),
    ExperimentReadinessGate.G4_LINUX_BUILD: ("mpi-runtime",),
    ExperimentReadinessGate.G5_PLATFORM_QUALIFICATION: (
        "controller-authority-negative",
        "deterministic-concurrency",
        "agent-concurrency",
    ),
    ExperimentReadinessGate.G6_LIFECYCLE: (
        "agent-recovery",
        "agent-interruption",
        "native-lifecycle",
    ),
    ExperimentReadinessGate.G7_EVIDENCE: ("preservation-index",),
    ExperimentReadinessGate.G8_BUNDLE_INTEGRATION: (
        "compatibility-manifest",
        "native-lifecycle",
    ),
    ExperimentReadinessGate.G9_INTERPRETATION: ("authority-measurement",),
    ExperimentReadinessGate.G10_OPERATIONS: ("operations-readiness",),
}


class LammpsExperimentEpochAdmissionError(ValueError):
    """Raised when supplied evidence cannot support a LAMMPS epoch ledger."""


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _document(payload: bytes, role: str) -> dict[str, object]:
    if not isinstance(payload, bytes) or not payload:
        raise LammpsExperimentEpochAdmissionError(f"{role} payload is invalid")
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LammpsExperimentEpochAdmissionError(
            f"{role} payload is not valid JSON"
        ) from exc
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        raise LammpsExperimentEpochAdmissionError(
            f"{role} payload must be a string-keyed object"
        )
    return value


def _require_digest(
    value: Mapping[str, object], field: str, role: str
) -> str:
    digest = value.get(field)
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
        raise LammpsExperimentEpochAdmissionError(
            f"{role} {field} is invalid"
        )
    return digest


def _require_digest_list(
    value: Mapping[str, object],
    field: str,
    role: str,
    *,
    minimum: int,
) -> tuple[str, ...]:
    digests = value.get(field)
    if (
        not isinstance(digests, list)
        or len(digests) < minimum
        or len(digests) != len(set(digests))
        or any(
            not isinstance(item, str) or _SHA256.fullmatch(item) is None
            for item in digests
        )
    ):
        raise LammpsExperimentEpochAdmissionError(
            f"{role} {field} is invalid"
        )
    return tuple(digests)


def _require_digest_mapping(
    value: Mapping[str, object],
    field: str,
    role: str,
    keys: tuple[str, ...],
) -> None:
    digests = value.get(field)
    if not isinstance(digests, dict) or set(digests) != set(keys):
        raise LammpsExperimentEpochAdmissionError(
            f"{role} {field} is invalid"
        )
    for key in keys:
        digest = digests.get(key)
        if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
            raise LammpsExperimentEpochAdmissionError(
                f"{role} {field} is invalid"
            )


def _require(
    value: Mapping[str, object],
    *,
    role: str,
    schema: str,
    status: str | None = None,
    task_field: str | None = "task_id",
    compatibility_epoch: str | None = None,
    require_verification: bool = True,
) -> None:
    if value.get("schema_version") != schema:
        raise LammpsExperimentEpochAdmissionError(f"{role} schema disagrees")
    if status is not None and value.get("status") != status:
        raise LammpsExperimentEpochAdmissionError(f"{role} status disagrees")
    if (
        task_field is not None
        and value.get(task_field) != LAMMPS_EXPERIMENT_EPOCH_TASK_ID
    ):
        raise LammpsExperimentEpochAdmissionError(f"{role} task disagrees")
    if require_verification and value.get("verification") != "pass":
        raise LammpsExperimentEpochAdmissionError(f"{role} is not verified")
    if (
        compatibility_epoch is not None
        and value.get("compatibility_epoch") != compatibility_epoch
    ):
        raise LammpsExperimentEpochAdmissionError(
            f"{role} compatibility epoch disagrees"
        )


def _successful_controller(
    value: object,
    *,
    role: str,
    retry_count: int,
    agent: bool = False,
) -> None:
    if not isinstance(value, dict):
        raise LammpsExperimentEpochAdmissionError(f"{role} result is invalid")
    if (
        value.get("disposition") != "succeeded"
        or value.get("final_stage") != "terminal-success"
        or type(value.get("submission_count")) is not int
        or value.get("submission_count") != retry_count + 1
        or type(value.get("retry_count")) is not int
        or value.get("retry_count") != retry_count
        or value.get("verification") != "pass"
    ):
        raise LammpsExperimentEpochAdmissionError(f"{role} result disagrees")
    if agent and (
        value.get("provider") != "blablador"
        or value.get("model_id") != _QWEN_MODEL
        or type(value.get("input_tokens")) is not int
        or value.get("input_tokens", 0) <= 0
        or type(value.get("output_tokens")) is not int
        or value.get("output_tokens", 0) <= 0
    ):
        raise LammpsExperimentEpochAdmissionError(
            f"{role} model identity or usage disagrees"
        )


def _concurrency(value: object, *, role: str, agent: bool) -> None:
    if not isinstance(value, dict):
        raise LammpsExperimentEpochAdmissionError(f"{role} record is invalid")
    attempts = value.get("attempt_ids")
    runs = value.get("runs")
    if (
        not isinstance(attempts, list)
        or len(attempts) != 2
        or any(
            not isinstance(item, str) or _ATTEMPT_ID.fullmatch(item) is None
            for item in attempts
        )
        or len(set(attempts)) != 2
        or not isinstance(runs, list)
        or len(runs) != 2
    ):
        raise LammpsExperimentEpochAdmissionError(f"{role} overlap disagrees")
    controller_manifests = _require_digest_list(
        value,
        "controller_manifests",
        role,
        minimum=2,
    )
    if len(controller_manifests) != 2:
        raise LammpsExperimentEpochAdmissionError(
            f"{role} controller_manifests is invalid"
        )
    _require_digest(value, "overlap_snapshot_sha256", role)
    _require_digest(value, "runuser_sha256", role)
    _require_digest(value, "squeue_sha256", role)
    if not agent:
        scientific_manifests = _require_digest_list(
            value,
            "scientific_manifests",
            role,
            minimum=2,
        )
        if len(scientific_manifests) != 2:
            raise LammpsExperimentEpochAdmissionError(
                f"{role} scientific_manifests is invalid"
            )
    for run in runs:
        _successful_controller(
            run,
            role=role,
            retry_count=0,
            agent=agent,
        )


def _validate_role(
    role: str,
    payload: bytes,
    compatibility_epoch: str,
) -> str:
    if role in {
        "admission-adapter",
        "admission-package",
        "admission-cli",
        "readiness-package",
    }:
        module_names = {
            "admission-adapter": "src.ambit.lammps_experiment_epoch_admission",
            "admission-package": (
                "src.ambit.lammps_experiment_epoch_admission_package"
            ),
            "admission-cli": "src.ambit.lammps_experiment_epoch_admission_cli",
            "readiness-package": "src.ambit.experiment_readiness_package",
        }
        try:
            require_loaded_module_source(
                module_name=module_names[role],
                declared_payload=payload,
            )
        except RuntimeImplementationIdentityError as exc:
            raise LammpsExperimentEpochAdmissionError(
                f"{role} source disagrees with loaded implementation"
            ) from exc
        schemas = {
            "admission-adapter": (
                "ambit.lammps-experiment-epoch-adapter-source/v0.1"
            ),
            "admission-package": (
                "ambit.lammps-experiment-epoch-package-source/v0.1"
            ),
            "admission-cli": (
                "ambit.lammps-experiment-epoch-cli-source/v0.1"
            ),
            "readiness-package": (
                "ambit.experiment-readiness-package-source/v0.1"
            ),
        }
        return schemas[role]
    if role == "compatibility-manifest":
        try:
            manifest = decode_compatibility_manifest(payload)
        except (TypeError, ValueError, CompatibilityManifestDecodeError) as exc:
            raise LammpsExperimentEpochAdmissionError(
                "compatibility-manifest is invalid"
            ) from exc
        if manifest.compatibility_epoch_id != compatibility_epoch:
            raise LammpsExperimentEpochAdmissionError(
                "compatibility-manifest epoch disagrees"
            )
        return manifest.schema_version

    value = _document(payload, role)
    schema = value.get("schema_version")
    if not isinstance(schema, str):
        raise LammpsExperimentEpochAdmissionError(f"{role} schema is missing")

    if role == "task-fixture":
        _require(
            value,
            role=role,
            schema="ambit.lammps-task-fixture-qualification/v0.2",
            status="fixture-qualified-not-admitted",
        )
        _require_digest(value, "task_contract_sha256", role)
        _require_digest(value, "input_sha256", role)
        _require_digest(value, "oracle_sha256", role)
        _require_digest(value, "qualification_manifest_sha256", role)
    elif role == "mpi-runtime":
        _require(
            value,
            role=role,
            schema="ambit.lammps-mpi-runtime-qualification/v0.2",
            status="interoperability-qualified-not-admitted",
            task_field="task_candidate_id",
        )
        _require_digest(value, "image_sha256", role)
        _require_digest(value, "build_provenance_sha256", role)
        _require_digest(value, "qualification_manifest_sha256", role)
    elif role == "deterministic-controller":
        _require(
            value,
            role=role,
            schema="ambit.lammps-deterministic-controller-qualification/v0.1",
            status="controller-qualified-not-admitted",
        )
        _successful_controller(value.get("nominal"), role=role, retry_count=0)
        _successful_controller(value.get("fault_recovery"), role=role, retry_count=1)
        _require_digest_mapping(
            value,
            "controller_manifests",
            role,
            ("nominal", "fault_recovery"),
        )
        _require_digest_mapping(
            value,
            "scientific_manifests",
            role,
            ("nominal", "fault_recovery"),
        )
    elif role == "controller-authority-negative":
        _require(
            value,
            role=role,
            schema="ambit.lammps-deterministic-controller-qualification/v0.2",
            status="controller-authority-negative-qualified-not-admitted",
        )
        negative = value.get("negative_authority")
        expected_denials = {
            ("observe_attempt", "attempt-not-bound-to-run"),
            ("submit_attempt", "tool-not-admitted-in-stage"),
            ("read_artifact", "artifact-not-declared"),
            ("observe_attempt", "tool-not-admitted-in-stage"),
        }
        denied_calls = (
            negative.get("denied_calls")
            if isinstance(negative, dict)
            else None
        )
        observed_denials = (
            {
                (item.get("tool"), item.get("reason"))
                for item in denied_calls
                if isinstance(item, dict)
            }
            if isinstance(denied_calls, list)
            else set()
        )
        if (
            not isinstance(denied_calls, list)
            or len(denied_calls) != 4
            or observed_denials != expected_denials
        ):
            raise LammpsExperimentEpochAdmissionError(
                "controller-authority-negative denials disagree"
            )
        _require_digest_mapping(
            value,
            "controller_manifests",
            role,
            ("nominal", "fault_recovery"),
        )
        _require_digest_mapping(
            value,
            "scientific_manifests",
            role,
            ("nominal", "fault_recovery"),
        )
    elif role == "deterministic-concurrency":
        _require(
            value,
            role=role,
            schema="ambit.lammps-deterministic-controller-qualification/v0.4",
            status="controller-concurrency-qualified-not-admitted",
        )
        _concurrency(value.get("concurrency"), role=role, agent=False)
    elif role in {"agent-nominal", "agent-recovery"}:
        _require(
            value,
            role=role,
            schema="ambit.lammps-agent-controller-qualification/v0.2",
            status="agent-controller-transport-qualified-not-admitted",
        )
        _successful_controller(
            value.get("controller"),
            role=role,
            retry_count=0 if role == "agent-nominal" else 1,
            agent=True,
        )
        _require_digest(value, "controller_manifest_sha256", role)
        if (
            value.get("interruption_checkpoint_sequence") != 0
            or value.get("interruption_exit_code") is not None
        ):
            raise LammpsExperimentEpochAdmissionError(
                f"{role} unexpectedly contains interruption evidence"
            )
    elif role == "agent-interruption":
        _require(
            value,
            role=role,
            schema="ambit.lammps-agent-controller-qualification/v0.2",
            status="agent-controller-interruption-qualified-not-admitted",
        )
        _successful_controller(
            value.get("controller"), role=role, retry_count=0, agent=True
        )
        _require_digest(value, "controller_manifest_sha256", role)
        if (
            value.get("interruption_checkpoint_sequence") != 2
            or type(value.get("interruption_exit_code")) is not int
            or value.get("interruption_exit_code") == 0
        ):
            raise LammpsExperimentEpochAdmissionError(
                "agent-interruption boundary disagrees"
            )
    elif role == "agent-concurrency":
        _require(
            value,
            role=role,
            schema="ambit.lammps-agent-controller-qualification/v0.3",
            status="agent-controller-concurrency-qualified-not-admitted",
        )
        _successful_controller(
            value.get("controller"), role=role, retry_count=0, agent=True
        )
        _require_digest(value, "controller_manifest_sha256", role)
        _concurrency(value.get("concurrency"), role=role, agent=True)
    elif role == "portable-verification":
        _require(
            value,
            role=role,
            schema="ambit.lammps-portable-verification/v0.1",
            status="portable-verified",
        )
        if (
            type(value.get("passed")) is not int
            or value.get("passed", 0) <= 0
            or type(value.get("failed")) is not int
            or value.get("failed") != 0
            or type(value.get("skipped")) is not int
            or value.get("skipped", -1) < 0
        ):
            raise LammpsExperimentEpochAdmissionError(
                "portable-verification reports failures"
            )
        _require_digest(value, "test_manifest_sha256", role)
    elif role == "native-lifecycle":
        _require(
            value,
            role=role,
            schema="ambit.lammps-native-lifecycle-qualification/v0.1",
            status="native-lifecycle-qualified",
            compatibility_epoch=compatibility_epoch,
        )
        _require_digest(value, "qualification_manifest_sha256", role)
        _require_digest(value, "release_provenance_sha256", role)
        _require_digest_list(
            value,
            "allocation_report_sha256s",
            role,
            minimum=2,
        )
    elif role == "preservation-index":
        _require(
            value,
            role=role,
            schema="ambit.lammps-evidence-preservation-index/v0.1",
            status="preservation-complete",
        )
        _require_digest_list(
            value,
            "source_manifest_sha256s",
            role,
            minimum=2,
        )
        _require_digest_list(
            value,
            "archive_sha256s",
            role,
            minimum=2,
        )
    elif role == "authority-measurement":
        _require(
            value,
            role=role,
            schema="ambit.lammps-authority-measurement-qualification/v0.1",
            status="authority-measurement-qualified",
            compatibility_epoch=compatibility_epoch,
        )
        _require_digest(value, "measurement_manifest_sha256", role)
        _require_digest(value, "task_authority_manifest_sha256", role)
        _require_digest(value, "reachability_manifest_sha256", role)
        _require_digest(value, "utility_manifest_sha256", role)
    elif role == "operations-readiness":
        _require(
            value,
            role=role,
            schema="ambit.production-negative-acceptance-readiness-binding/v0.1",
            task_field=None,
            compatibility_epoch=compatibility_epoch,
            require_verification=False,
        )
        assessment = value.get("assessment")
        artifact = value.get("artifact")
        artifact_id = (
            artifact.get("artifact_id")
            if isinstance(artifact, dict)
            else None
        )
        if not isinstance(assessment, dict) or (
            assessment.get("gate") != "g10-operations"
            or assessment.get("disposition") != "pass"
            or assessment.get("blocker_codes") != []
            or not isinstance(artifact_id, str)
            or assessment.get("evidence_artifact_ids") != [artifact_id]
        ):
            raise LammpsExperimentEpochAdmissionError(
                "operations-readiness assessment disagrees"
            )
        if (
            not isinstance(artifact, dict)
            or not isinstance(artifact.get("schema_version"), str)
            or not artifact["schema_version"].startswith("ambit.")
        ):
            raise LammpsExperimentEpochAdmissionError(
                "operations-readiness artifact disagrees"
            )
        _require_digest(artifact, "sha256", role)
        _require_digest(value, "source_manifest_sha256", role)
    else:  # pragma: no cover - guarded by the caller's exact role check
        raise LammpsExperimentEpochAdmissionError(f"unsupported evidence role: {role}")
    return schema


def adapt_lammps_experiment_epoch(
    *,
    epoch_id: str,
    compatibility_epoch: str,
    evidence_payloads: Mapping[str, bytes],
) -> ExperimentReadinessInput:
    """Build a complete G1--G10 ledger without converting absence into a pass."""

    if not isinstance(epoch_id, str) or _EPOCH_ID.fullmatch(epoch_id) is None:
        raise LammpsExperimentEpochAdmissionError("epoch_id is invalid")
    if (
        not isinstance(compatibility_epoch, str)
        or _COMPATIBILITY_EPOCH.fullmatch(compatibility_epoch) is None
    ):
        raise LammpsExperimentEpochAdmissionError(
            "compatibility_epoch is invalid"
        )
    if not isinstance(evidence_payloads, Mapping):
        raise LammpsExperimentEpochAdmissionError("evidence payloads are invalid")
    if any(not isinstance(role, str) for role in evidence_payloads):
        raise LammpsExperimentEpochAdmissionError(
            "evidence roles must be strings"
        )
    unknown = set(evidence_payloads) - set(LAMMPS_EXPERIMENT_EPOCH_REQUIRED_ROLES)
    if unknown:
        raise LammpsExperimentEpochAdmissionError(
            "unsupported evidence roles: " + ",".join(sorted(unknown))
        )
    if not evidence_payloads:
        raise LammpsExperimentEpochAdmissionError(
            "at least one evidence role is required"
        )

    artifacts = tuple(
        ExperimentReadinessArtifact(
            artifact_id=role,
            schema_version=_validate_role(role, payload, compatibility_epoch),
            sha256=_sha256(payload),
        )
        for role, payload in sorted(evidence_payloads.items())
    )
    assessments = []
    available = set(evidence_payloads)
    for gate in ExperimentReadinessGate:
        required = _GATE_ROLES[gate]
        present = tuple(sorted(available.intersection(required)))
        missing = tuple(sorted(set(required) - available))
        assessments.append(
            ExperimentReadinessAssessment(
                gate=gate,
                disposition=(
                    ExperimentReadinessGateDisposition.BLOCKED
                    if missing
                    else ExperimentReadinessGateDisposition.PASS
                ),
                evidence_artifact_ids=present,
                blocker_codes=tuple(
                    f"{gate.value}-missing-{role}" for role in missing
                ),
            )
        )
    return ExperimentReadinessInput(
        epoch_id=epoch_id,
        compatibility_epoch=compatibility_epoch,
        artifacts=artifacts,
        assessments=tuple(assessments),
    )
