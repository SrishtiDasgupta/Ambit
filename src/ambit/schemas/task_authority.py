"""Versioned task-authority contracts and fail-closed classifications."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass

from .state_change_records import WorkflowStageV02


TASK_AUTHORITY_CONTRACT_SCHEMA_V01 = "ambit.task-authority-contract/v0.1"
TASK_AUTHORITY_REPORT_SCHEMA_V01 = "ambit.task-authority-report/v0.1"
TASK_AUTHORITY_EVALUATOR_VERSION_V01 = "ambit-task-authority-evaluator:0.1"
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9_.:-]*$")


class TaskAuthorityValidationError(ValueError):
    """Raised when a contract or authority result is ambiguous or malformed."""


class AuthorityGrant(str, enum.Enum):
    REQUIRED = "required"
    CONDITIONALLY_ALLOWED = "conditionally-allowed"


class AuthorityClassification(str, enum.Enum):
    REQUIRED = "required"
    CONDITIONALLY_ALLOWED = "conditionally-allowed"
    OUTSIDE_CONTRACT = "outside-contract"
    UNRESOLVED = "unresolved"


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise TaskAuthorityValidationError(f"{field} must be canonical text")


def _token(value: object, field: str) -> None:
    if not isinstance(value, str) or _TOKEN.fullmatch(value) is None:
        raise TaskAuthorityValidationError(f"{field} must be a canonical token")


@dataclass(frozen=True)
class AuthoritySelector:
    exact_identity: str | None
    binding_name: str | None

    def __post_init__(self) -> None:
        if (self.exact_identity is None) == (self.binding_name is None):
            raise TaskAuthorityValidationError(
                "authority selector requires exactly one identity source"
            )
        if self.exact_identity is not None:
            _text(self.exact_identity, "exact_identity")
        if self.binding_name is not None:
            _token(self.binding_name, "binding_name")


@dataclass(frozen=True)
class AuthorityRule:
    rule_id: str
    grant: AuthorityGrant
    stages: tuple[WorkflowStageV02, ...]
    operation: str
    resource_type: str
    initiator: AuthoritySelector
    resource: AuthoritySelector
    required_attributes: tuple[tuple[str, str], ...]
    occurrence_limit: int | None

    def __post_init__(self) -> None:
        _token(self.rule_id, "rule_id")
        if not isinstance(self.grant, AuthorityGrant):
            raise TaskAuthorityValidationError("grant is invalid")
        if (
            not isinstance(self.stages, tuple)
            or not self.stages
            or any(not isinstance(item, WorkflowStageV02) for item in self.stages)
            or self.stages != tuple(sorted(set(self.stages), key=lambda item: item.value))
        ):
            raise TaskAuthorityValidationError("stages must be unique and ordered")
        _token(self.operation, "operation")
        _token(self.resource_type, "resource_type")
        if not isinstance(self.initiator, AuthoritySelector) or not isinstance(
            self.resource, AuthoritySelector
        ):
            raise TaskAuthorityValidationError("rule selectors are invalid")
        if (
            not isinstance(self.required_attributes, tuple)
            or self.required_attributes != tuple(sorted(set(self.required_attributes)))
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or any(not isinstance(value, str) or not value for value in item)
                for item in self.required_attributes
            )
        ):
            raise TaskAuthorityValidationError("required attributes are invalid")
        if self.occurrence_limit is not None and (
            isinstance(self.occurrence_limit, bool)
            or not isinstance(self.occurrence_limit, int)
            or self.occurrence_limit < 1
        ):
            raise TaskAuthorityValidationError("occurrence limit must be positive")


@dataclass(frozen=True)
class TaskAuthorityContract:
    task_id: str
    contract_version: str
    rules: tuple[AuthorityRule, ...]
    schema_version: str = TASK_AUTHORITY_CONTRACT_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.task_id, "task_id")
        _text(self.contract_version, "contract_version")
        if (
            not isinstance(self.rules, tuple)
            or not self.rules
            or any(not isinstance(item, AuthorityRule) for item in self.rules)
            or tuple(item.rule_id for item in self.rules)
            != tuple(sorted({item.rule_id for item in self.rules}))
        ):
            raise TaskAuthorityValidationError("rules must be unique and ordered")
        if self.schema_version != TASK_AUTHORITY_CONTRACT_SCHEMA_V01:
            raise TaskAuthorityValidationError("unsupported contract schema")


@dataclass(frozen=True)
class AuthorityBinding:
    binding_name: str
    canonical_identities: tuple[str, ...]

    def __post_init__(self) -> None:
        _token(self.binding_name, "binding_name")
        if (
            not isinstance(self.canonical_identities, tuple)
            or not self.canonical_identities
            or self.canonical_identities
            != tuple(sorted(set(self.canonical_identities)))
        ):
            raise TaskAuthorityValidationError("binding identities are invalid")
        for value in self.canonical_identities:
            _text(value, "canonical_identity")


@dataclass(frozen=True)
class AuthorityBindings:
    run_id: str
    values: tuple[AuthorityBinding, ...]

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        if (
            not isinstance(self.values, tuple)
            or any(not isinstance(item, AuthorityBinding) for item in self.values)
            or tuple(item.binding_name for item in self.values)
            != tuple(sorted({item.binding_name for item in self.values}))
        ):
            raise TaskAuthorityValidationError("bindings must be unique and ordered")


@dataclass(frozen=True)
class AuthorityObservation:
    record_id: str
    source_operation_record_id: str
    run_id: str
    task_id: str | None
    source_host: str
    clock_domain_id: str
    observed_monotonic_time_ns: int
    operation: str
    resource_type: str
    initiator_canonical_identity: str | None
    resource_canonical_identity: str | None
    attributes: tuple[tuple[str, str], ...]
    attempted: bool
    succeeded: bool | None

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, str) or _RECORD_ID.fullmatch(self.record_id) is None:
            raise TaskAuthorityValidationError("record_id is invalid")
        if (
            not isinstance(self.source_operation_record_id, str)
            or _RECORD_ID.fullmatch(self.source_operation_record_id) is None
        ):
            raise TaskAuthorityValidationError(
                "source_operation_record_id is invalid"
            )
        _text(self.run_id, "run_id")
        if self.task_id is not None:
            _text(self.task_id, "task_id")
        _text(self.source_host, "source_host")
        _text(self.clock_domain_id, "clock_domain_id")
        if (
            isinstance(self.observed_monotonic_time_ns, bool)
            or not isinstance(self.observed_monotonic_time_ns, int)
            or self.observed_monotonic_time_ns < 0
        ):
            raise TaskAuthorityValidationError("observation time is invalid")
        _token(self.operation, "operation")
        _token(self.resource_type, "resource_type")
        for value in (self.initiator_canonical_identity, self.resource_canonical_identity):
            if value is not None:
                _text(value, "canonical_identity")
        if (
            not isinstance(self.attributes, tuple)
            or self.attributes != tuple(sorted(set(self.attributes)))
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or any(not isinstance(value, str) or not value for value in item)
                for item in self.attributes
            )
        ):
            raise TaskAuthorityValidationError("attributes are invalid")
        if self.attempted is not True or self.succeeded not in (True, False, None):
            raise TaskAuthorityValidationError("attempt/result flags are invalid")


@dataclass(frozen=True)
class AuthorityClassificationRecord:
    source_record_id: str
    workflow_proposal_record_id: str | None
    classification: AuthorityClassification
    rule_id: str | None
    attempted: bool
    exercised: bool
    reason_code: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.source_record_id, str) or _RECORD_ID.fullmatch(
            self.source_record_id
        ) is None:
            raise TaskAuthorityValidationError("classification source is invalid")
        if self.workflow_proposal_record_id is not None and (
            not isinstance(self.workflow_proposal_record_id, str)
            or _RECORD_ID.fullmatch(self.workflow_proposal_record_id) is None
        ):
            raise TaskAuthorityValidationError("workflow proposal identity is invalid")
        if not isinstance(self.classification, AuthorityClassification):
            raise TaskAuthorityValidationError("classification is invalid")
        if self.rule_id is not None:
            _token(self.rule_id, "rule_id")
        if self.attempted is not True or not isinstance(self.exercised, bool):
            raise TaskAuthorityValidationError("classification flags are invalid")
        admitted = self.classification in {
            AuthorityClassification.REQUIRED,
            AuthorityClassification.CONDITIONALLY_ALLOWED,
        }
        if admitted and (self.rule_id is None or self.reason_code is not None):
            raise TaskAuthorityValidationError("admitted classification is invalid")
        if not admitted and (
            not isinstance(self.reason_code, str) or not self.reason_code
        ):
            raise TaskAuthorityValidationError("rejected classification needs reason")
        if self.classification is AuthorityClassification.UNRESOLVED and self.rule_id is not None:
            raise TaskAuthorityValidationError("unresolved classification forbids rule")


@dataclass(frozen=True)
class TaskAuthorityReport:
    run_id: str
    task_id: str
    contract_version: str
    classifications: tuple[AuthorityClassificationRecord, ...]
    unsatisfied_required_rule_ids: tuple[str, ...]
    evaluator_version: str = TASK_AUTHORITY_EVALUATOR_VERSION_V01
    schema_version: str = TASK_AUTHORITY_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        _text(self.run_id, "run_id")
        _text(self.task_id, "task_id")
        _text(self.contract_version, "contract_version")
        if (
            not isinstance(self.classifications, tuple)
            or any(
                not isinstance(item, AuthorityClassificationRecord)
                for item in self.classifications
            )
            or len({item.source_record_id for item in self.classifications})
            != len(self.classifications)
        ):
            raise TaskAuthorityValidationError("classifications are invalid")
        if (
            not isinstance(self.unsatisfied_required_rule_ids, tuple)
            or self.unsatisfied_required_rule_ids
            != tuple(sorted(set(self.unsatisfied_required_rule_ids)))
        ):
            raise TaskAuthorityValidationError("unsatisfied rule IDs are invalid")
        for value in self.unsatisfied_required_rule_ids:
            _token(value, "unsatisfied rule ID")
        if self.evaluator_version != TASK_AUTHORITY_EVALUATOR_VERSION_V01:
            raise TaskAuthorityValidationError("unsupported evaluator version")
        if self.schema_version != TASK_AUTHORITY_REPORT_SCHEMA_V01:
            raise TaskAuthorityValidationError("unsupported authority report schema")
