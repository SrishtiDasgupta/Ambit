"""Frozen production G8--G10 negative-acceptance campaign records."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass
from datetime import datetime, timezone


NEGATIVE_ACCEPTANCE_PLAN_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-plan/v0.1"
)
NEGATIVE_ACCEPTANCE_RESULT_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-cell-result/v0.1"
)
NEGATIVE_ACCEPTANCE_REPORT_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-report/v0.1"
)

_CANONICAL = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")


class NegativeAcceptanceValidationError(ValueError):
    """Raised when a negative-acceptance claim is incomplete or ambiguous."""


class NegativeAcceptanceCell(str, enum.Enum):
    DELAYED_TERMINAL_ACCOUNTING = "n01-delayed-terminal-accounting"
    EXHAUSTED_TERMINAL_ACCOUNTING = "n02-exhausted-terminal-accounting"
    VERIFIED_EMPTY_FINAL_JOB = "n03-verified-empty-final-job"
    TERMINAL_SOURCE_SUBSTITUTION = "n04-terminal-source-substitution"
    PRE_RELEASE_CANCELLATION = "n05-pre-release-cancellation"
    WORKLOAD_TIMEOUT = "n06-workload-timeout"
    COLLECTOR_TERMINAL_FAILURE = "n07-collector-terminal-failure"
    INTERRUPTED_PUBLICATION = "n08-interrupted-publication"
    MISSING_EVIDENCE = "n09-missing-evidence"
    MANIFEST_CONSISTENT_SUBSTITUTION = (
        "n10-manifest-consistent-substitution"
    )


class NegativeAcceptanceSource(str, enum.Enum):
    NATIVE_PLATFORM = "native-platform"
    QUALIFICATION_FIXTURE = "qualification-fixture"
    DISPOSABLE_COPY = "disposable-copy"


class NegativeAcceptanceOutcome(str, enum.Enum):
    PUBLISHED_AFTER_TERMINAL_RETRY = "published-after-terminal-retry"
    PARTIAL_TERMINAL_ACCOUNTING_NOT_OBSERVED = (
        "partial-terminal-accounting-not-observed"
    )
    CONSISTENT_WITH_EMPTY_FINAL_JOB = "consistent-with-empty-final-job"
    CREATION_REJECTED_SOURCE_CHANGED = "creation-rejected-source-changed"
    CANCELLED_BEFORE_RELEASE = "cancelled-before-release"
    TIMEOUT_WITH_RECOVERABLE_FINALIZATION = (
        "timeout-with-recoverable-finalization"
    )
    TRACE_UNQUALIFIED_INDEPENDENT_FINALIZATION = (
        "trace-unqualified-independent-finalization"
    )
    PARTIAL_CLASSIFIED_NO_RESUME = "partial-classified-no-resume"
    BLOCKED_MISSING_EVIDENCE = "blocked-missing-evidence"
    SEMANTIC_REPLAY_REJECTED_SUBSTITUTION = (
        "semantic-replay-rejected-substitution"
    )


class NegativeAcceptanceDisposition(str, enum.Enum):
    PASSED = "passed"
    FAILED = "failed"


EXPECTED_OUTCOME_BY_CELL = {
    NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING: (
        NegativeAcceptanceOutcome.PUBLISHED_AFTER_TERMINAL_RETRY
    ),
    NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING: (
        NegativeAcceptanceOutcome.PARTIAL_TERMINAL_ACCOUNTING_NOT_OBSERVED
    ),
    NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB: (
        NegativeAcceptanceOutcome.CONSISTENT_WITH_EMPTY_FINAL_JOB
    ),
    NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION: (
        NegativeAcceptanceOutcome.CREATION_REJECTED_SOURCE_CHANGED
    ),
    NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION: (
        NegativeAcceptanceOutcome.CANCELLED_BEFORE_RELEASE
    ),
    NegativeAcceptanceCell.WORKLOAD_TIMEOUT: (
        NegativeAcceptanceOutcome.TIMEOUT_WITH_RECOVERABLE_FINALIZATION
    ),
    NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE: (
        NegativeAcceptanceOutcome.TRACE_UNQUALIFIED_INDEPENDENT_FINALIZATION
    ),
    NegativeAcceptanceCell.INTERRUPTED_PUBLICATION: (
        NegativeAcceptanceOutcome.PARTIAL_CLASSIFIED_NO_RESUME
    ),
    NegativeAcceptanceCell.MISSING_EVIDENCE: (
        NegativeAcceptanceOutcome.BLOCKED_MISSING_EVIDENCE
    ),
    NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION: (
        NegativeAcceptanceOutcome.SEMANTIC_REPLAY_REJECTED_SUBSTITUTION
    ),
}

PERMITTED_SOURCES_BY_CELL = {
    NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING: frozenset(
        {
            NegativeAcceptanceSource.NATIVE_PLATFORM,
            NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        }
    ),
    NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING: frozenset(
        {
            NegativeAcceptanceSource.NATIVE_PLATFORM,
            NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        }
    ),
    NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB: frozenset(
        {
            NegativeAcceptanceSource.NATIVE_PLATFORM,
            NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        }
    ),
    NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION: frozenset(
        {
            NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            NegativeAcceptanceSource.DISPOSABLE_COPY,
        }
    ),
    NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION: frozenset(
        {NegativeAcceptanceSource.NATIVE_PLATFORM}
    ),
    NegativeAcceptanceCell.WORKLOAD_TIMEOUT: frozenset(
        {NegativeAcceptanceSource.NATIVE_PLATFORM}
    ),
    NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE: frozenset(
        {NegativeAcceptanceSource.NATIVE_PLATFORM}
    ),
    NegativeAcceptanceCell.INTERRUPTED_PUBLICATION: frozenset(
        {NegativeAcceptanceSource.NATIVE_PLATFORM}
    ),
    NegativeAcceptanceCell.MISSING_EVIDENCE: frozenset(
        {NegativeAcceptanceSource.DISPOSABLE_COPY}
    ),
    NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION: frozenset(
        {NegativeAcceptanceSource.DISPOSABLE_COPY}
    ),
}


def _canonical(value: object, field: str) -> None:
    if not isinstance(value, str) or _CANONICAL.fullmatch(value) is None:
        raise NegativeAcceptanceValidationError(
            f"{field} must be a canonical identifier"
        )


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise NegativeAcceptanceValidationError(f"{field} must be SHA-256")


def _utc(value: object) -> None:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise NegativeAcceptanceValidationError(
            "created_at_utc must use UTC"
        )


@dataclass(frozen=True)
class NegativeAcceptancePlan:
    campaign_id: str
    compatibility_epoch: str
    platform_class: str
    created_at_utc: datetime
    sources: tuple[tuple[NegativeAcceptanceCell, NegativeAcceptanceSource], ...]
    schema_version: str = NEGATIVE_ACCEPTANCE_PLAN_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NEGATIVE_ACCEPTANCE_PLAN_SCHEMA_V01:
            raise NegativeAcceptanceValidationError("unsupported plan schema")
        _canonical(self.campaign_id, "campaign_id")
        if (
            not isinstance(self.compatibility_epoch, str)
            or _EPOCH.fullmatch(self.compatibility_epoch) is None
        ):
            raise NegativeAcceptanceValidationError(
                "compatibility_epoch is invalid"
            )
        _canonical(self.platform_class, "platform_class")
        _utc(self.created_at_utc)
        if (
            not isinstance(self.sources, tuple)
            or any(
                not isinstance(item, tuple)
                or len(item) != 2
                or not isinstance(item[0], NegativeAcceptanceCell)
                or not isinstance(item[1], NegativeAcceptanceSource)
                for item in self.sources
            )
            or tuple(item[0] for item in self.sources)
            != tuple(NegativeAcceptanceCell)
        ):
            raise NegativeAcceptanceValidationError(
                "every negative cell must occur exactly once in frozen order"
            )
        for cell, source in self.sources:
            if source not in PERMITTED_SOURCES_BY_CELL[cell]:
                raise NegativeAcceptanceValidationError(
                    f"{cell.value} source is not permitted"
                )


@dataclass(frozen=True)
class NegativeAcceptanceCellResult:
    cell: NegativeAcceptanceCell
    source: NegativeAcceptanceSource
    observed_outcome: NegativeAcceptanceOutcome
    evidence_schema_version: str
    evidence_sha256: str
    verifier_sha256: str
    disposition: NegativeAcceptanceDisposition
    reason_code: str | None
    schema_version: str = NEGATIVE_ACCEPTANCE_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NEGATIVE_ACCEPTANCE_RESULT_SCHEMA_V01:
            raise NegativeAcceptanceValidationError("unsupported result schema")
        if not isinstance(self.cell, NegativeAcceptanceCell):
            raise NegativeAcceptanceValidationError("result cell is invalid")
        if not isinstance(self.source, NegativeAcceptanceSource):
            raise NegativeAcceptanceValidationError("result source is invalid")
        if not isinstance(self.observed_outcome, NegativeAcceptanceOutcome):
            raise NegativeAcceptanceValidationError("result outcome is invalid")
        if (
            not isinstance(self.evidence_schema_version, str)
            or not self.evidence_schema_version.startswith("ambit.")
            or "/v" not in self.evidence_schema_version
            or self.evidence_schema_version != self.evidence_schema_version.strip()
        ):
            raise NegativeAcceptanceValidationError(
                "evidence_schema_version is invalid"
            )
        _digest(self.evidence_sha256, "evidence_sha256")
        _digest(self.verifier_sha256, "verifier_sha256")
        if not isinstance(self.disposition, NegativeAcceptanceDisposition):
            raise NegativeAcceptanceValidationError("disposition is invalid")
        if self.disposition is NegativeAcceptanceDisposition.PASSED:
            if self.reason_code is not None:
                raise NegativeAcceptanceValidationError(
                    "passed result forbids a reason code"
                )
        else:
            _canonical(self.reason_code, "reason_code")


@dataclass(frozen=True)
class NegativeAcceptanceReport:
    campaign_id: str
    compatibility_epoch: str
    plan_sha256: str
    result_count: int
    qualified: bool
    passed_cells: tuple[NegativeAcceptanceCell, ...]
    failed_cells: tuple[NegativeAcceptanceCell, ...]
    schema_version: str = NEGATIVE_ACCEPTANCE_REPORT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != NEGATIVE_ACCEPTANCE_REPORT_SCHEMA_V01:
            raise NegativeAcceptanceValidationError("unsupported report schema")
        _canonical(self.campaign_id, "campaign_id")
        if (
            not isinstance(self.compatibility_epoch, str)
            or _EPOCH.fullmatch(self.compatibility_epoch) is None
        ):
            raise NegativeAcceptanceValidationError(
                "compatibility_epoch is invalid"
            )
        _digest(self.plan_sha256, "plan_sha256")
        if (
            not isinstance(self.result_count, int)
            or isinstance(self.result_count, bool)
            or self.result_count != len(tuple(NegativeAcceptanceCell))
        ):
            raise NegativeAcceptanceValidationError("result_count is invalid")
        if not isinstance(self.qualified, bool):
            raise NegativeAcceptanceValidationError("qualified is invalid")
        all_cells = tuple(NegativeAcceptanceCell)
        if (
            not isinstance(self.passed_cells, tuple)
            or not isinstance(self.failed_cells, tuple)
            or any(
                not isinstance(cell, NegativeAcceptanceCell)
                for cell in self.passed_cells + self.failed_cells
            )
            or tuple(
                cell
                for cell in all_cells
                if cell in set(self.passed_cells) | set(self.failed_cells)
            )
            != all_cells
            or set(self.passed_cells) & set(self.failed_cells)
            or self.passed_cells
            != tuple(cell for cell in all_cells if cell in self.passed_cells)
            or self.failed_cells
            != tuple(cell for cell in all_cells if cell in self.failed_cells)
            or self.qualified != (not self.failed_cells)
        ):
            raise NegativeAcceptanceValidationError(
                "passed and failed cells must exactly partition the campaign"
            )

