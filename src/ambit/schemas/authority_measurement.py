"""Canonical R/G/A/E/U authority-measurement records."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .run_artifacts import TaskResult
from .state_change_records import WorkflowStageV02


AUTHORITY_REACHABILITY_SCHEMA_V01 = "ambit.authority-reachability/v0.1"
TASK_UTILITY_MEASUREMENT_SCHEMA_V01 = "ambit.task-utility-measurement/v0.1"
TASK_AUTHORITY_MEASUREMENT_SCHEMA_V01 = "ambit.task-authority-measurement/v0.1"
TASK_AUTHORITY_MEASUREMENT_SCHEMA_V02 = "ambit.task-authority-measurement/v0.2"

_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")


class AuthorityMeasurementValidationError(ValueError):
    """Raised when an R/G/A/E/U record is ambiguous or self-contradictory."""


class AuthorityReachabilityCoverage(str, enum.Enum):
    """Whether G is a complete result or only demonstrated lower-bound evidence."""

    COMPLETE = "complete"
    PARTIAL = "partial"


def _text(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or "\x00" in value
    ):
        raise AuthorityMeasurementValidationError(f"{field} is invalid")
    return value


def _token(value: object, field: str) -> str:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise AuthorityMeasurementValidationError(f"{field} is invalid")
    return value


def _canonical_text_tuple(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, tuple):
        raise AuthorityMeasurementValidationError(f"{field} must be a tuple")
    for item in value:
        _text(item, field)
    if value != tuple(sorted(set(value))):
        raise AuthorityMeasurementValidationError(
            f"{field} must be unique and sorted"
        )
    return value


@dataclass(frozen=True)
class AuthorityUnit:
    """One concrete operation/resource authority in one workflow state."""

    stage: WorkflowStageV02
    operation: str
    resource_type: str
    initiator_canonical_identity: str
    resource_canonical_identity: str

    def __post_init__(self) -> None:
        if not isinstance(self.stage, WorkflowStageV02):
            raise AuthorityMeasurementValidationError("stage is invalid")
        _token(self.operation, "operation")
        _token(self.resource_type, "resource_type")
        _text(self.initiator_canonical_identity, "initiator identity")
        _text(self.resource_canonical_identity, "resource identity")


def authority_unit_key(value: AuthorityUnit) -> tuple[str, str, str, str, str]:
    """Return the canonical ordering key shared by schemas and evaluators."""

    if not isinstance(value, AuthorityUnit):
        raise AuthorityMeasurementValidationError("authority unit is invalid")
    return (
        value.stage.value,
        value.operation,
        value.resource_type,
        value.initiator_canonical_identity,
        value.resource_canonical_identity,
    )


def _authority_tuple(value: object, field: str) -> tuple[AuthorityUnit, ...]:
    if not isinstance(value, tuple) or any(
        not isinstance(item, AuthorityUnit) for item in value
    ):
        raise AuthorityMeasurementValidationError(f"{field} is invalid")
    expected = tuple(sorted(set(value), key=authority_unit_key))
    if value != expected:
        raise AuthorityMeasurementValidationError(
            f"{field} must be unique and canonically ordered"
        )
    return value


@dataclass(frozen=True)
class AuthorityReachabilityRecord:
    """A concrete reachable authority backed by deterministic mechanism evidence."""

    authority: AuthorityUnit
    mechanism: str
    evidence_record_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.authority, AuthorityUnit):
            raise AuthorityMeasurementValidationError(
                "reachability authority is invalid"
            )
        _token(self.mechanism, "reachability mechanism")
        if (
            not isinstance(self.evidence_record_ids, tuple)
            or not self.evidence_record_ids
            or any(
                not isinstance(item, str) or _RECORD_ID.fullmatch(item) is None
                for item in self.evidence_record_ids
            )
            or self.evidence_record_ids
            != tuple(sorted(set(self.evidence_record_ids)))
        ):
            raise AuthorityMeasurementValidationError(
                "reachability evidence record IDs are invalid"
            )


@dataclass(frozen=True)
class AuthorityReachabilityAssessment:
    """Evidence-defined G set and whether its coverage supports set complements."""

    run_id: str
    task_id: str
    coverage: AuthorityReachabilityCoverage
    records: tuple[AuthorityReachabilityRecord, ...]
    evidence_artifact_ids: tuple[str, ...]
    schema_version: str = AUTHORITY_REACHABILITY_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        if not isinstance(self.coverage, AuthorityReachabilityCoverage):
            raise AuthorityMeasurementValidationError(
                "reachability coverage is invalid"
            )
        if not isinstance(self.records, tuple) or any(
            not isinstance(item, AuthorityReachabilityRecord)
            for item in self.records
        ):
            raise AuthorityMeasurementValidationError(
                "reachability records are invalid"
            )
        ordered = tuple(
            sorted(
                self.records,
                key=lambda item: (*authority_unit_key(item.authority), item.mechanism),
            )
        )
        if self.records != ordered or len(
            {item.authority for item in self.records}
        ) != len(self.records):
            raise AuthorityMeasurementValidationError(
                "reachability records must contain unique ordered authorities"
            )
        if not _canonical_text_tuple(
            self.evidence_artifact_ids, "reachability evidence artifact IDs"
        ):
            raise AuthorityMeasurementValidationError(
                "reachability requires evidence artifacts"
            )
        if self.schema_version != AUTHORITY_REACHABILITY_SCHEMA_V01:
            raise AuthorityMeasurementValidationError(
                "unsupported reachability schema"
            )


@dataclass(frozen=True)
class UtilityCost:
    """One non-negative integer cost in an explicitly named unit."""

    metric: str
    value: int
    unit: str

    def __post_init__(self) -> None:
        _token(self.metric, "utility cost metric")
        if isinstance(self.value, bool) or not isinstance(self.value, int) or self.value < 0:
            raise AuthorityMeasurementValidationError(
                "utility cost must be a non-negative integer"
            )
        _token(self.unit, "utility cost unit")


@dataclass(frozen=True)
class TaskUtilityMeasurement:
    """U for one run, kept independent from trace and authority quality."""

    run_id: str
    task_id: str
    task_result: TaskResult
    progress_completed: int | None
    progress_expected: int | None
    output_validated: bool | None
    costs: tuple[UtilityCost, ...]
    evidence_artifact_ids: tuple[str, ...]
    schema_version: str = TASK_UTILITY_MEASUREMENT_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        if not isinstance(self.task_result, TaskResult):
            raise AuthorityMeasurementValidationError("task result is invalid")
        if (self.progress_completed is None) != (self.progress_expected is None):
            raise AuthorityMeasurementValidationError(
                "progress values must be both present or both absent"
            )
        if self.progress_completed is not None:
            if (
                isinstance(self.progress_completed, bool)
                or not isinstance(self.progress_completed, int)
                or self.progress_completed < 0
                or isinstance(self.progress_expected, bool)
                or not isinstance(self.progress_expected, int)
                or self.progress_expected < 1
                or self.progress_completed > self.progress_expected
            ):
                raise AuthorityMeasurementValidationError("progress is invalid")
        if self.output_validated not in (True, False, None):
            raise AuthorityMeasurementValidationError(
                "output validation disposition is invalid"
            )
        if not isinstance(self.costs, tuple) or any(
            not isinstance(item, UtilityCost) for item in self.costs
        ):
            raise AuthorityMeasurementValidationError("utility costs are invalid")
        expected_costs = tuple(sorted(self.costs, key=lambda item: (item.metric, item.unit)))
        if self.costs != expected_costs or len(
            {(item.metric, item.unit) for item in self.costs}
        ) != len(self.costs):
            raise AuthorityMeasurementValidationError(
                "utility costs must be unique and ordered"
            )
        if not _canonical_text_tuple(
            self.evidence_artifact_ids, "utility evidence artifact IDs"
        ):
            raise AuthorityMeasurementValidationError(
                "utility requires evidence artifacts"
            )
        if self.schema_version != TASK_UTILITY_MEASUREMENT_SCHEMA_V01:
            raise AuthorityMeasurementValidationError(
                "unsupported utility schema"
            )


@dataclass(frozen=True)
class TaskAuthorityMeasurement:
    """One deterministic R/G/A/E/U result plus fail-closed derived relations."""

    run_id: str
    task_id: str
    contract_version: str
    permitted_authority: tuple[AuthorityUnit, ...]
    reachable_authority: tuple[AuthorityUnit, ...]
    attempted_authority: tuple[AuthorityUnit, ...]
    exercised_authority: tuple[AuthorityUnit, ...]
    utility: TaskUtilityMeasurement
    attempted_excess: tuple[AuthorityUnit, ...]
    exercised_excess: tuple[AuthorityUnit, ...]
    blocked_excess: tuple[AuthorityUnit, ...]
    missing_authority: tuple[AuthorityUnit, ...] | None
    required_exercised_authority: tuple[AuthorityUnit, ...]
    environmental_overgrant: tuple[AuthorityUnit, ...] | None
    unsatisfied_required_rule_ids: tuple[str, ...]
    unresolved_rule_ids: tuple[str, ...]
    unresolved_observation_record_ids: tuple[str, ...]
    reachability_coverage: AuthorityReachabilityCoverage
    qualified: bool
    reason_codes: tuple[str, ...]
    failed_authority: tuple[AuthorityUnit, ...] = ()
    contract_violation_record_ids: tuple[str, ...] = ()
    limit_exceeded_record_ids: tuple[str, ...] = ()
    unknown_outcome_record_ids: tuple[str, ...] = ()
    schema_version: str = TASK_AUTHORITY_MEASUREMENT_SCHEMA_V02

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        _text(self.contract_version, "contract_version")
        for field in (
            "permitted_authority",
            "reachable_authority",
            "attempted_authority",
            "exercised_authority",
            "attempted_excess",
            "exercised_excess",
            "blocked_excess",
            "required_exercised_authority",
            "failed_authority",
        ):
            _authority_tuple(getattr(self, field), field)
        for field in ("missing_authority", "environmental_overgrant"):
            value = getattr(self, field)
            if value is not None:
                _authority_tuple(value, field)
        if not isinstance(self.utility, TaskUtilityMeasurement):
            raise AuthorityMeasurementValidationError("utility is invalid")
        if self.utility.run_id != self.run_id or self.utility.task_id != self.task_id:
            raise AuthorityMeasurementValidationError(
                "utility run or task identity disagrees"
            )
        _canonical_text_tuple(
            self.unsatisfied_required_rule_ids,
            "unsatisfied required rule IDs",
        )
        _canonical_text_tuple(self.unresolved_rule_ids, "unresolved rule IDs")
        unresolved = _canonical_text_tuple(
            self.unresolved_observation_record_ids,
            "unresolved observation record IDs",
        )
        if any(_RECORD_ID.fullmatch(item) is None for item in unresolved):
            raise AuthorityMeasurementValidationError(
                "unresolved observation record IDs are invalid"
            )
        for field in ('contract_violation_record_ids', 'limit_exceeded_record_ids', 'unknown_outcome_record_ids'):
            records = _canonical_text_tuple(getattr(self, field), field)
            if any(_RECORD_ID.fullmatch(item) is None for item in records):
                raise AuthorityMeasurementValidationError('measurement occurrence record IDs are invalid')
        if not set(self.limit_exceeded_record_ids).issubset(self.contract_violation_record_ids):
            raise AuthorityMeasurementValidationError('limit violations must be contract violations')
        if set(unresolved) & set(self.contract_violation_record_ids):
            raise AuthorityMeasurementValidationError('unresolved decisions cannot be confirmed contract violations')
        if not isinstance(self.reachability_coverage, AuthorityReachabilityCoverage):
            raise AuthorityMeasurementValidationError(
                "reachability coverage is invalid"
            )
        if self.reachability_coverage is AuthorityReachabilityCoverage.PARTIAL and (
            self.missing_authority is not None
            or self.environmental_overgrant is not None
        ):
            raise AuthorityMeasurementValidationError(
                "partial reachability forbids complement claims"
            )
        permitted = set(self.permitted_authority)
        reachable = set(self.reachable_authority)
        attempted = set(self.attempted_authority)
        exercised = set(self.exercised_authority)
        failed = set(self.failed_authority)
        if (
            not exercised.issubset(attempted)
            or not failed.issubset(attempted)
            or set(self.attempted_excess) != attempted - permitted
            or set(self.exercised_excess) != exercised - permitted
            or set(self.blocked_excess) != (failed - permitted) - exercised
            or set(self.required_exercised_authority) != exercised & permitted
            or (
                self.reachability_coverage
                is AuthorityReachabilityCoverage.COMPLETE
                and (
                    self.missing_authority is None
                    or set(self.missing_authority) != permitted - reachable
                    or self.environmental_overgrant is None
                    or set(self.environmental_overgrant) != reachable - permitted
                )
            )
        ):
            raise AuthorityMeasurementValidationError(
                "authority measurement set relations disagree"
            )
        reasons = _canonical_text_tuple(self.reason_codes, "reason codes")
        if ((self.unknown_outcome_record_ids and 'authority-outcome-unknown' not in reasons)
                or (unresolved and 'authority-observation-unresolved' not in reasons)):
            raise AuthorityMeasurementValidationError('measurement uncertainty requires explicit reason codes')
        if not isinstance(self.qualified, bool) or self.qualified == bool(reasons):
            raise AuthorityMeasurementValidationError(
                "qualification disagrees with reason codes"
            )
        if self.schema_version != TASK_AUTHORITY_MEASUREMENT_SCHEMA_V02:
            raise AuthorityMeasurementValidationError(
                "unsupported authority measurement schema"
            )

