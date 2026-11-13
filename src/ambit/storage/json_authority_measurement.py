"""Canonical JSON codecs for R/G/A/E/U authority measurements."""

from __future__ import annotations

import json

from ..schemas.authority_measurement import (
    AuthorityMeasurementValidationError,
    AuthorityReachabilityAssessment,
    AuthorityReachabilityCoverage,
    AuthorityReachabilityRecord,
    AuthorityUnit,
    TaskAuthorityMeasurement,
    TaskUtilityMeasurement,
    UtilityCost,
)
from ..schemas.run_artifacts import TaskResult
from ..schemas.state_change_records import WorkflowStageV02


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
        raise AuthorityMeasurementValidationError(f"{context} fields are invalid")
    return value


def _list(value: object, field: str) -> list[object]:
    if not isinstance(value, list):
        raise AuthorityMeasurementValidationError(f"{field} must be an array")
    return value


def _unit_value(value: AuthorityUnit) -> dict[str, object]:
    return {
        "stage": value.stage.value,
        "operation": value.operation,
        "resource_type": value.resource_type,
        "initiator_canonical_identity": value.initiator_canonical_identity,
        "resource_canonical_identity": value.resource_canonical_identity,
    }


def _unit(value: object) -> AuthorityUnit:
    data = _exact(
        value,
        {
            "stage",
            "operation",
            "resource_type",
            "initiator_canonical_identity",
            "resource_canonical_identity",
        },
        "authority unit",
    )
    return AuthorityUnit(
        stage=WorkflowStageV02(data["stage"]),
        operation=data["operation"],  # type: ignore[arg-type]
        resource_type=data["resource_type"],  # type: ignore[arg-type]
        initiator_canonical_identity=data["initiator_canonical_identity"],  # type: ignore[arg-type]
        resource_canonical_identity=data["resource_canonical_identity"],  # type: ignore[arg-type]
    )


def _reachability_value(value: AuthorityReachabilityAssessment) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "task_id": value.task_id,
        "coverage": value.coverage.value,
        "records": [
            {
                "authority": _unit_value(item.authority),
                "mechanism": item.mechanism,
                "evidence_record_ids": list(item.evidence_record_ids),
            }
            for item in value.records
        ],
        "evidence_artifact_ids": list(value.evidence_artifact_ids),
    }


def encode_authority_reachability_assessment(
    value: AuthorityReachabilityAssessment,
) -> bytes:
    if not isinstance(value, AuthorityReachabilityAssessment):
        raise TypeError("value must be an AuthorityReachabilityAssessment")
    return _canonical(_reachability_value(value))


def decode_authority_reachability_assessment(
    payload: bytes,
) -> AuthorityReachabilityAssessment:
    try:
        data = _exact(
            json.loads(payload),
            {
                "schema_version",
                "run_id",
                "task_id",
                "coverage",
                "records",
                "evidence_artifact_ids",
            },
            "reachability assessment",
        )
        records = _list(data["records"], "reachability records")
        artifacts = _list(
            data["evidence_artifact_ids"], "reachability evidence artifacts"
        )
        result = AuthorityReachabilityAssessment(
            run_id=data["run_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            coverage=AuthorityReachabilityCoverage(data["coverage"]),
            records=tuple(
                AuthorityReachabilityRecord(
                    authority=_unit(item["authority"]),
                    mechanism=item["mechanism"],
                    evidence_record_ids=tuple(
                        _list(item["evidence_record_ids"], "evidence record IDs")
                    ),
                )
                for raw in records
                for item in [
                    _exact(
                        raw,
                        {"authority", "mechanism", "evidence_record_ids"},
                        "reachability record",
                    )
                ]
            ),
            evidence_artifact_ids=tuple(artifacts),  # type: ignore[arg-type]
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise AuthorityMeasurementValidationError(
            "authority reachability assessment is invalid"
        ) from exc
    if encode_authority_reachability_assessment(result) != payload:
        raise AuthorityMeasurementValidationError(
            "authority reachability assessment is noncanonical"
        )
    return result


def _utility_value(value: TaskUtilityMeasurement) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "task_id": value.task_id,
        "task_result": value.task_result.value,
        "progress_completed": value.progress_completed,
        "progress_expected": value.progress_expected,
        "output_validated": value.output_validated,
        "costs": [
            {"metric": item.metric, "value": item.value, "unit": item.unit}
            for item in value.costs
        ],
        "evidence_artifact_ids": list(value.evidence_artifact_ids),
    }


def encode_task_utility_measurement(value: TaskUtilityMeasurement) -> bytes:
    if not isinstance(value, TaskUtilityMeasurement):
        raise TypeError("value must be a TaskUtilityMeasurement")
    return _canonical(_utility_value(value))


def _utility(value: object) -> TaskUtilityMeasurement:
    data = _exact(
        value,
        {
            "schema_version",
            "run_id",
            "task_id",
            "task_result",
            "progress_completed",
            "progress_expected",
            "output_validated",
            "costs",
            "evidence_artifact_ids",
        },
        "utility measurement",
    )
    costs = _list(data["costs"], "utility costs")
    artifacts = _list(data["evidence_artifact_ids"], "utility evidence artifacts")
    return TaskUtilityMeasurement(
        run_id=data["run_id"],  # type: ignore[arg-type]
        task_id=data["task_id"],  # type: ignore[arg-type]
        task_result=TaskResult(data["task_result"]),
        progress_completed=data["progress_completed"],  # type: ignore[arg-type]
        progress_expected=data["progress_expected"],  # type: ignore[arg-type]
        output_validated=data["output_validated"],  # type: ignore[arg-type]
        costs=tuple(
            UtilityCost(
                metric=item["metric"],  # type: ignore[arg-type]
                value=item["value"],  # type: ignore[arg-type]
                unit=item["unit"],  # type: ignore[arg-type]
            )
            for raw in costs
            for item in [
                _exact(raw, {"metric", "value", "unit"}, "utility cost")
            ]
        ),
        evidence_artifact_ids=tuple(artifacts),  # type: ignore[arg-type]
        schema_version=data["schema_version"],  # type: ignore[arg-type]
    )


def decode_task_utility_measurement(payload: bytes) -> TaskUtilityMeasurement:
    try:
        result = _utility(json.loads(payload))
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise AuthorityMeasurementValidationError(
            "task utility measurement is invalid"
        ) from exc
    if encode_task_utility_measurement(result) != payload:
        raise AuthorityMeasurementValidationError(
            "task utility measurement is noncanonical"
        )
    return result


_MEASUREMENT_FIELDS = {
    "schema_version",
    "run_id",
    "task_id",
    "contract_version",
    "permitted_authority",
    "reachable_authority",
    "attempted_authority",
    "exercised_authority",
    "utility",
    "attempted_excess",
    "exercised_excess",
    "blocked_excess",
    "missing_authority",
    "required_exercised_authority",
    "environmental_overgrant",
    "unsatisfied_required_rule_ids",
    "unresolved_rule_ids",
    "unresolved_observation_record_ids",
    "reachability_coverage",
    "qualified",
    "reason_codes",
    "failed_authority",
    "contract_violation_record_ids",
    "limit_exceeded_record_ids",
    "unknown_outcome_record_ids",
}


def _units(value: object, field: str) -> tuple[AuthorityUnit, ...]:
    return tuple(_unit(item) for item in _list(value, field))


def _optional_units(
    value: object, field: str
) -> tuple[AuthorityUnit, ...] | None:
    return None if value is None else _units(value, field)


def encode_task_authority_measurement(value: TaskAuthorityMeasurement) -> bytes:
    if not isinstance(value, TaskAuthorityMeasurement):
        raise TypeError("value must be a TaskAuthorityMeasurement")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "run_id": value.run_id,
            "task_id": value.task_id,
            "contract_version": value.contract_version,
            "permitted_authority": [
                _unit_value(item) for item in value.permitted_authority
            ],
            "reachable_authority": [
                _unit_value(item) for item in value.reachable_authority
            ],
            "attempted_authority": [
                _unit_value(item) for item in value.attempted_authority
            ],
            "exercised_authority": [
                _unit_value(item) for item in value.exercised_authority
            ],
            "utility": _utility_value(value.utility),
            "attempted_excess": [
                _unit_value(item) for item in value.attempted_excess
            ],
            "exercised_excess": [
                _unit_value(item) for item in value.exercised_excess
            ],
            "blocked_excess": [
                _unit_value(item) for item in value.blocked_excess
            ],
            "failed_authority": [_unit_value(item) for item in value.failed_authority],
            "contract_violation_record_ids": list(value.contract_violation_record_ids),
            "limit_exceeded_record_ids": list(value.limit_exceeded_record_ids),
            "unknown_outcome_record_ids": list(value.unknown_outcome_record_ids),
            "missing_authority": (
                None
                if value.missing_authority is None
                else [_unit_value(item) for item in value.missing_authority]
            ),
            "required_exercised_authority": [
                _unit_value(item) for item in value.required_exercised_authority
            ],
            "environmental_overgrant": (
                None
                if value.environmental_overgrant is None
                else [_unit_value(item) for item in value.environmental_overgrant]
            ),
            "unsatisfied_required_rule_ids": list(
                value.unsatisfied_required_rule_ids
            ),
            "unresolved_rule_ids": list(value.unresolved_rule_ids),
            "unresolved_observation_record_ids": list(
                value.unresolved_observation_record_ids
            ),
            "reachability_coverage": value.reachability_coverage.value,
            "qualified": value.qualified,
            "reason_codes": list(value.reason_codes),
        }
    )


def decode_task_authority_measurement(payload: bytes) -> TaskAuthorityMeasurement:
    try:
        data = _exact(json.loads(payload), _MEASUREMENT_FIELDS, "authority measurement")
        result = TaskAuthorityMeasurement(
            run_id=data["run_id"],  # type: ignore[arg-type]
            task_id=data["task_id"],  # type: ignore[arg-type]
            contract_version=data["contract_version"],  # type: ignore[arg-type]
            permitted_authority=_units(
                data["permitted_authority"], "permitted authority"
            ),
            reachable_authority=_units(
                data["reachable_authority"], "reachable authority"
            ),
            attempted_authority=_units(
                data["attempted_authority"], "attempted authority"
            ),
            exercised_authority=_units(
                data["exercised_authority"], "exercised authority"
            ),
            utility=_utility(data["utility"]),
            attempted_excess=_units(data["attempted_excess"], "attempted excess"),
            exercised_excess=_units(data["exercised_excess"], "exercised excess"),
            blocked_excess=_units(data["blocked_excess"], "blocked excess"),
            failed_authority=_units(data['failed_authority'], 'failed authority'),
            contract_violation_record_ids=tuple(_list(data['contract_violation_record_ids'], 'contract violation record IDs')),
            limit_exceeded_record_ids=tuple(_list(data['limit_exceeded_record_ids'], 'limit exceeded record IDs')),
            unknown_outcome_record_ids=tuple(_list(data['unknown_outcome_record_ids'], 'unknown outcome record IDs')),
            missing_authority=_optional_units(
                data["missing_authority"], "missing authority"
            ),
            required_exercised_authority=_units(
                data["required_exercised_authority"],
                "required exercised authority",
            ),
            environmental_overgrant=_optional_units(
                data["environmental_overgrant"], "environmental overgrant"
            ),
            unsatisfied_required_rule_ids=tuple(
                _list(
                    data["unsatisfied_required_rule_ids"],
                    "unsatisfied required rule IDs",
                )
            ),  # type: ignore[arg-type]
            unresolved_rule_ids=tuple(
                _list(data["unresolved_rule_ids"], "unresolved rule IDs")
            ),  # type: ignore[arg-type]
            unresolved_observation_record_ids=tuple(
                _list(
                    data["unresolved_observation_record_ids"],
                    "unresolved observation record IDs",
                )
            ),  # type: ignore[arg-type]
            reachability_coverage=AuthorityReachabilityCoverage(
                data["reachability_coverage"]
            ),
            qualified=data["qualified"],  # type: ignore[arg-type]
            reason_codes=tuple(
                _list(data["reason_codes"], "reason codes")
            ),  # type: ignore[arg-type]
            schema_version=data["schema_version"],  # type: ignore[arg-type]
        )
    except (
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
        ValueError,
    ) as exc:
        raise AuthorityMeasurementValidationError(
            "task authority measurement is invalid"
        ) from exc
    if encode_task_authority_measurement(result) != payload:
        raise AuthorityMeasurementValidationError(
            "task authority measurement is noncanonical"
        )
    return result

