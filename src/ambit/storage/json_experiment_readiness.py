"""Canonical JSON codecs for experiment-readiness inputs and decisions."""

from __future__ import annotations

import json

from ..schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessDecision,
    ExperimentReadinessDisposition,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
    ExperimentReadinessValidationError,
)


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _exact(value: object, fields: set[str], context: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ExperimentReadinessValidationError(f"{context} fields are invalid")
    return value


def _artifact_value(value: ExperimentReadinessArtifact) -> dict[str, str]:
    return {
        "artifact_id": value.artifact_id,
        "schema_version": value.schema_version,
        "sha256": value.sha256,
    }


def _assessment_value(
    value: ExperimentReadinessAssessment,
) -> dict[str, object]:
    return {
        "gate": value.gate.value,
        "disposition": value.disposition.value,
        "evidence_artifact_ids": list(value.evidence_artifact_ids),
        "blocker_codes": list(value.blocker_codes),
    }


def encode_experiment_readiness_input(value: ExperimentReadinessInput) -> bytes:
    if not isinstance(value, ExperimentReadinessInput):
        raise TypeError("value must be an ExperimentReadinessInput")
    # Revalidation prevents serialization of instances corrupted via object internals.
    ExperimentReadinessInput(
        epoch_id=value.epoch_id,
        compatibility_epoch=value.compatibility_epoch,
        artifacts=value.artifacts,
        assessments=value.assessments,
        schema_version=value.schema_version,
    )
    return _canonical(
        {
            "schema_version": value.schema_version,
            "epoch_id": value.epoch_id,
            "compatibility_epoch": value.compatibility_epoch,
            "artifacts": [_artifact_value(item) for item in value.artifacts],
            "assessments": [
                _assessment_value(item) for item in value.assessments
            ],
        }
    )


def decode_experiment_readiness_input(payload: bytes) -> ExperimentReadinessInput:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "epoch_id",
                "compatibility_epoch",
                "artifacts",
                "assessments",
            },
            "experiment-readiness input",
        )
        raw_artifacts = data["artifacts"]
        raw_assessments = data["assessments"]
        if not isinstance(raw_artifacts, list) or not isinstance(
            raw_assessments, list
        ):
            raise ExperimentReadinessValidationError(
                "experiment-readiness arrays are invalid"
            )
        artifacts = tuple(
            ExperimentReadinessArtifact(
                artifact_id=item["artifact_id"],  # type: ignore[arg-type]
                schema_version=item["schema_version"],  # type: ignore[arg-type]
                sha256=item["sha256"],  # type: ignore[arg-type]
            )
            for raw in raw_artifacts
            for item in [_exact(
                raw,
                {"artifact_id", "schema_version", "sha256"},
                "readiness artifact",
            )]
        )
        assessments = tuple(
            ExperimentReadinessAssessment(
                gate=ExperimentReadinessGate(item["gate"]),
                disposition=ExperimentReadinessGateDisposition(
                    item["disposition"]
                ),
                evidence_artifact_ids=tuple(
                    item["evidence_artifact_ids"]  # type: ignore[arg-type]
                ),
                blocker_codes=tuple(item["blocker_codes"]),  # type: ignore[arg-type]
            )
            for raw in raw_assessments
            for item in [_exact(
                raw,
                {
                    "gate",
                    "disposition",
                    "evidence_artifact_ids",
                    "blocker_codes",
                },
                "readiness assessment",
            )]
        )
        result = ExperimentReadinessInput(
            epoch_id=data["epoch_id"],  # type: ignore[arg-type]
            compatibility_epoch=data["compatibility_epoch"],  # type: ignore[arg-type]
            artifacts=artifacts,
            assessments=assessments,
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise ExperimentReadinessValidationError(
            "experiment-readiness input is invalid"
        ) from exc
    if encode_experiment_readiness_input(result) != payload:
        raise ExperimentReadinessValidationError(
            "experiment-readiness input is noncanonical"
        )
    return result


def encode_experiment_readiness_decision(
    value: ExperimentReadinessDecision,
) -> bytes:
    if not isinstance(value, ExperimentReadinessDecision):
        raise TypeError("value must be an ExperimentReadinessDecision")
    ExperimentReadinessDecision(
        epoch_id=value.epoch_id,
        compatibility_epoch=value.compatibility_epoch,
        disposition=value.disposition,
        passed_gates=value.passed_gates,
        blocked_gates=value.blocked_gates,
        blocker_codes=value.blocker_codes,
        schema_version=value.schema_version,
    )
    return _canonical(
        {
            "schema_version": value.schema_version,
            "epoch_id": value.epoch_id,
            "compatibility_epoch": value.compatibility_epoch,
            "disposition": value.disposition.value,
            "passed_gates": [item.value for item in value.passed_gates],
            "blocked_gates": [item.value for item in value.blocked_gates],
            "blocker_codes": list(value.blocker_codes),
        }
    )


def decode_experiment_readiness_decision(
    payload: bytes,
) -> ExperimentReadinessDecision:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "epoch_id",
                "compatibility_epoch",
                "disposition",
                "passed_gates",
                "blocked_gates",
                "blocker_codes",
            },
            "experiment-readiness decision",
        )
        result = ExperimentReadinessDecision(
            epoch_id=data["epoch_id"],  # type: ignore[arg-type]
            compatibility_epoch=data["compatibility_epoch"],  # type: ignore[arg-type]
            disposition=ExperimentReadinessDisposition(data["disposition"]),
            passed_gates=tuple(
                ExperimentReadinessGate(item)
                for item in data["passed_gates"]  # type: ignore[union-attr]
            ),
            blocked_gates=tuple(
                ExperimentReadinessGate(item)
                for item in data["blocked_gates"]  # type: ignore[union-attr]
            ),
            blocker_codes=tuple(data["blocker_codes"]),  # type: ignore[arg-type]
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise ExperimentReadinessValidationError(
            "experiment-readiness decision is invalid"
        ) from exc
    if encode_experiment_readiness_decision(result) != payload:
        raise ExperimentReadinessValidationError(
            "experiment-readiness decision is noncanonical"
        )
    return result

