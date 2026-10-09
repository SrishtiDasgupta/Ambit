"""Frozen production-qualification contract for the filesystem sensor."""

from __future__ import annotations

import enum
from dataclasses import dataclass

from .filesystem_sensor_records import FilesystemSensorScopeMatch


FILESYSTEM_QUALIFICATION_CELL_SCHEMA_V01 = (
    "ambit.filesystem-sensor-qualification-cell/v0.1"
)
FILESYSTEM_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.filesystem-sensor-qualification-result/v0.1"
)
FILESYSTEM_QUALIFICATION_WORKLOAD_SCHEMA_V01 = (
    "ambit.filesystem-qualification-workload/v0.1"
)
FILESYSTEM_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01 = (
    "ambit.filesystem-sensor-qualification-campaign-outcome/v0.1"
)


class FilesystemQualificationValidationError(ValueError):
    """Raised when a filesystem qualification declaration is ambiguous."""


class FilesystemQualificationProfile(str, enum.Enum):
    EXISTING_SUCCESS = "existing-success"
    MISSING_FAILURE = "missing-failure"
    PERMISSION_DENIED = "permission-denied"
    LONG_PATH_TRUNCATION = "long-path-truncation"
    REPEATED_OPEN = "repeated-open"
    CONCURRENT_OPEN = "concurrent-open"
    RAPID_THREAD_CHURN = "rapid-thread-churn"
    DESCENDANT_SCOPE = "descendant-scope"
    OUTSIDE_SCOPE = "outside-scope"
    LOSS_SENTINEL = "loss-sentinel"
    INTERRUPTED_INFLIGHT = "interrupted-inflight"


class FilesystemQualificationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"
    UNQUALIFIED = "unqualified"


def _positive(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise FilesystemQualificationValidationError(
            f"{field} must be a positive integer"
        )
    return value


def _name(value: object, field: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value in {".", ".."}
        or "/" in value
        or "\x00" in value
    ):
        raise FilesystemQualificationValidationError(
            f"{field} must be a simple non-empty name"
        )
    return value


@dataclass(frozen=True)
class FilesystemQualificationCell:
    cell_id: str
    profile: FilesystemQualificationProfile
    repeat: int
    scope_match: FilesystemSensorScopeMatch
    expected_attempts: int
    ring_capacity_bytes: int
    drain_interval_microseconds: int
    schema_version: str = FILESYSTEM_QUALIFICATION_CELL_SCHEMA_V01

    def __post_init__(self) -> None:
        _name(self.cell_id, "cell_id")
        if not isinstance(self.profile, FilesystemQualificationProfile):
            raise FilesystemQualificationValidationError("profile is invalid")
        _positive(self.repeat, "repeat")
        if not isinstance(self.scope_match, FilesystemSensorScopeMatch):
            raise FilesystemQualificationValidationError("scope_match is invalid")
        _positive(self.expected_attempts, "expected_attempts")
        _positive(self.ring_capacity_bytes, "ring_capacity_bytes")
        if self.ring_capacity_bytes < 4096 or self.ring_capacity_bytes & (
            self.ring_capacity_bytes - 1
        ):
            raise FilesystemQualificationValidationError(
                "ring_capacity_bytes must be a power of two >= 4096"
            )
        _positive(self.drain_interval_microseconds, "drain_interval_microseconds")
        if self.drain_interval_microseconds > 1_000_000:
            raise FilesystemQualificationValidationError(
                "drain_interval_microseconds must be <= 1000000"
            )
        if self.profile is FilesystemQualificationProfile.DESCENDANT_SCOPE:
            if self.scope_match is not FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS:
                raise FilesystemQualificationValidationError(
                    "descendant-scope requires target-and-descendants"
                )
        elif self.profile is FilesystemQualificationProfile.OUTSIDE_SCOPE:
            if self.scope_match is not FilesystemSensorScopeMatch.EXACT:
                raise FilesystemQualificationValidationError(
                    "outside-scope requires exact scope"
                )
        elif self.scope_match is not FilesystemSensorScopeMatch.EXACT:
            raise FilesystemQualificationValidationError(
                "only descendant-scope uses target-and-descendants"
            )
        if self.profile in {
            FilesystemQualificationProfile.EXISTING_SUCCESS,
            FilesystemQualificationProfile.MISSING_FAILURE,
            FilesystemQualificationProfile.PERMISSION_DENIED,
            FilesystemQualificationProfile.LONG_PATH_TRUNCATION,
            FilesystemQualificationProfile.DESCENDANT_SCOPE,
            FilesystemQualificationProfile.OUTSIDE_SCOPE,
            FilesystemQualificationProfile.INTERRUPTED_INFLIGHT,
        } and self.expected_attempts != 1:
            raise FilesystemQualificationValidationError(
                f"{self.profile.value} requires exactly one attempted open"
            )
        if self.profile is FilesystemQualificationProfile.LOSS_SENTINEL:
            if self.ring_capacity_bytes != 4096:
                raise FilesystemQualificationValidationError(
                    "loss-sentinel requires the fixed 4096-byte ring"
                )
            if self.drain_interval_microseconds != 1_000_000:
                raise FilesystemQualificationValidationError(
                    "loss-sentinel requires the fixed 1000000-us drain interval"
                )
        if self.schema_version != FILESYSTEM_QUALIFICATION_CELL_SCHEMA_V01:
            raise FilesystemQualificationValidationError(
                "unsupported filesystem qualification cell schema"
            )


@dataclass(frozen=True)
class FilesystemQualificationResult:
    cell_id: str
    profile: FilesystemQualificationProfile
    disposition: FilesystemQualificationDisposition
    observed_events: int | None
    observed_tgids: int | None
    observed_tids: int | None
    terminal_status: str | None
    failures: tuple[str, ...]
    schema_version: str = FILESYSTEM_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        _name(self.cell_id, "cell_id")
        if not isinstance(self.profile, FilesystemQualificationProfile):
            raise FilesystemQualificationValidationError("profile is invalid")
        if not isinstance(self.disposition, FilesystemQualificationDisposition):
            raise FilesystemQualificationValidationError("disposition is invalid")
        for field in ("observed_events", "observed_tgids", "observed_tids"):
            value = getattr(self, field)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value < 0
            ):
                raise FilesystemQualificationValidationError(
                    f"{field} must be non-negative or null"
                )
        if self.terminal_status is not None and not self.terminal_status:
            raise FilesystemQualificationValidationError(
                "terminal_status must be non-empty or null"
            )
        if (
            not isinstance(self.failures, tuple)
            or any(not isinstance(item, str) or not item for item in self.failures)
            or tuple(sorted(set(self.failures))) != self.failures
        ):
            raise FilesystemQualificationValidationError(
                "failures must be unique and ordered"
            )
        if (self.disposition is FilesystemQualificationDisposition.PASS) == bool(
            self.failures
        ):
            raise FilesystemQualificationValidationError(
                "disposition and failures disagree"
            )
        if self.schema_version != FILESYSTEM_QUALIFICATION_RESULT_SCHEMA_V01:
            raise FilesystemQualificationValidationError(
                "unsupported filesystem qualification result schema"
            )


@dataclass(frozen=True)
class FilesystemQualificationWorkloadResult:
    profile: FilesystemQualificationProfile
    attempts: int
    completed: int
    succeeded: int
    denied: int
    failed: int
    mismatched: int
    pid: int
    started_monotonic_ns: int
    finished_monotonic_ns: int
    schema_version: str = FILESYSTEM_QUALIFICATION_WORKLOAD_SCHEMA_V01

    def __post_init__(self) -> None:
        if not isinstance(self.profile, FilesystemQualificationProfile):
            raise FilesystemQualificationValidationError("profile is invalid")
        _positive(self.attempts, "attempts")
        for field in ("completed", "succeeded", "denied", "failed", "mismatched"):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise FilesystemQualificationValidationError(
                    f"{field} must be a non-negative integer"
                )
        _positive(self.pid, "pid")
        _positive(self.started_monotonic_ns, "started_monotonic_ns")
        _positive(self.finished_monotonic_ns, "finished_monotonic_ns")
        if self.finished_monotonic_ns < self.started_monotonic_ns:
            raise FilesystemQualificationValidationError(
                "workload finish cannot predate its start"
            )
        if self.completed != self.succeeded + self.denied + self.failed:
            raise FilesystemQualificationValidationError(
                "workload outcome counts do not sum to completed"
            )
        if self.completed > self.attempts or self.mismatched > self.completed:
            raise FilesystemQualificationValidationError(
                "workload counters exceed attempted or completed operations"
            )
        if self.schema_version != FILESYSTEM_QUALIFICATION_WORKLOAD_SCHEMA_V01:
            raise FilesystemQualificationValidationError(
                "unsupported filesystem qualification workload schema"
            )


@dataclass(frozen=True)
class FilesystemQualificationResultBinding:
    cell_id: str
    result_sha256: str

    def __post_init__(self) -> None:
        _name(self.cell_id, "cell_id")
        if (
            not isinstance(self.result_sha256, str)
            or len(self.result_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.result_sha256)
        ):
            raise FilesystemQualificationValidationError(
                "result_sha256 must be lowercase SHA-256"
            )


@dataclass(frozen=True)
class FilesystemQualificationCampaignOutcome:
    campaign_id: str
    node_name: str
    matrix_sha256: str
    result_bindings: tuple[FilesystemQualificationResultBinding, ...]
    disposition: FilesystemQualificationDisposition
    failures: tuple[str, ...]
    schema_version: str = FILESYSTEM_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01

    def __post_init__(self) -> None:
        _name(self.campaign_id, "campaign_id")
        _name(self.node_name, "node_name")
        if (
            not isinstance(self.matrix_sha256, str)
            or len(self.matrix_sha256) != 64
            or any(character not in "0123456789abcdef" for character in self.matrix_sha256)
        ):
            raise FilesystemQualificationValidationError(
                "matrix_sha256 must be lowercase SHA-256"
            )
        if not isinstance(self.result_bindings, tuple) or any(
            not isinstance(item, FilesystemQualificationResultBinding)
            for item in self.result_bindings
        ):
            raise FilesystemQualificationValidationError(
                "result_bindings must contain result bindings"
            )
        expected_ids = tuple(
            item.cell_id for item in build_filesystem_qualification_matrix()
        )
        if tuple(item.cell_id for item in self.result_bindings) != expected_ids:
            raise FilesystemQualificationValidationError(
                "result bindings must follow the complete frozen matrix"
            )
        if not isinstance(self.disposition, FilesystemQualificationDisposition):
            raise FilesystemQualificationValidationError(
                "campaign disposition is invalid"
            )
        if (
            not isinstance(self.failures, tuple)
            or any(not isinstance(item, str) or not item for item in self.failures)
            or tuple(sorted(set(self.failures))) != self.failures
        ):
            raise FilesystemQualificationValidationError(
                "campaign failures must be unique and ordered"
            )
        if (self.disposition is FilesystemQualificationDisposition.PASS) == bool(
            self.failures
        ):
            raise FilesystemQualificationValidationError(
                "campaign disposition and failures disagree"
            )
        if self.schema_version != FILESYSTEM_QUALIFICATION_CAMPAIGN_OUTCOME_SCHEMA_V01:
            raise FilesystemQualificationValidationError(
                "unsupported filesystem qualification campaign outcome schema"
            )


def build_filesystem_qualification_matrix(
    *, normal_repeats: int = 3
) -> tuple[FilesystemQualificationCell, ...]:
    """Return the fixed v0.1 White Lion production-qualification matrix."""

    _positive(normal_repeats, "normal_repeats")
    regular = (
        (FilesystemQualificationProfile.EXISTING_SUCCESS, 1),
        (FilesystemQualificationProfile.MISSING_FAILURE, 1),
        (FilesystemQualificationProfile.PERMISSION_DENIED, 1),
        (FilesystemQualificationProfile.LONG_PATH_TRUNCATION, 1),
        (FilesystemQualificationProfile.REPEATED_OPEN, 64),
        (FilesystemQualificationProfile.CONCURRENT_OPEN, 64),
        (FilesystemQualificationProfile.RAPID_THREAD_CHURN, 128),
        (FilesystemQualificationProfile.DESCENDANT_SCOPE, 1),
        (FilesystemQualificationProfile.OUTSIDE_SCOPE, 1),
    )
    cells: list[FilesystemQualificationCell] = []
    for repeat in range(1, normal_repeats + 1):
        for profile, attempts in regular:
            cells.append(
                FilesystemQualificationCell(
                    cell_id=f"{profile.value}-r{repeat}",
                    profile=profile,
                    repeat=repeat,
                    scope_match=(
                        FilesystemSensorScopeMatch.TARGET_AND_DESCENDANTS
                        if profile is FilesystemQualificationProfile.DESCENDANT_SCOPE
                        else FilesystemSensorScopeMatch.EXACT
                    ),
                    expected_attempts=attempts,
                    ring_capacity_bytes=262_144,
                    drain_interval_microseconds=1_000,
                )
            )
    cells.extend(
        (
            FilesystemQualificationCell(
                cell_id="loss-sentinel-r1",
                profile=FilesystemQualificationProfile.LOSS_SENTINEL,
                repeat=1,
                scope_match=FilesystemSensorScopeMatch.EXACT,
                expected_attempts=16_384,
                ring_capacity_bytes=4_096,
                drain_interval_microseconds=1_000_000,
            ),
            FilesystemQualificationCell(
                cell_id="interrupted-inflight-r1",
                profile=FilesystemQualificationProfile.INTERRUPTED_INFLIGHT,
                repeat=1,
                scope_match=FilesystemSensorScopeMatch.EXACT,
                expected_attempts=1,
                ring_capacity_bytes=262_144,
                drain_interval_microseconds=1_000,
            ),
        )
    )
    return tuple(cells)


def qualify_filesystem_matrix(
    cells: tuple[FilesystemQualificationCell, ...],
    results: tuple[FilesystemQualificationResult, ...],
) -> tuple[str, ...]:
    """Return ordered campaign failure codes; an empty tuple is qualification."""

    expected = build_filesystem_qualification_matrix()
    if cells != expected:
        raise FilesystemQualificationValidationError(
            "qualification cells do not equal the frozen v0.1 matrix"
        )
    if len(results) != len(cells):
        raise FilesystemQualificationValidationError(
            "every qualification cell must have exactly one result"
        )
    indexed = {item.cell_id: item for item in results}
    if len(indexed) != len(results) or set(indexed) != {item.cell_id for item in cells}:
        raise FilesystemQualificationValidationError(
            "qualification result identities do not match the matrix"
        )
    failures: list[str] = []
    for cell in cells:
        result = indexed[cell.cell_id]
        if result.profile is not cell.profile:
            raise FilesystemQualificationValidationError(
                f"{cell.cell_id} result profile disagrees"
            )
        if result.disposition is not FilesystemQualificationDisposition.PASS:
            failures.append(f"{cell.cell_id}-{result.disposition.value}")
    return tuple(sorted(failures))
