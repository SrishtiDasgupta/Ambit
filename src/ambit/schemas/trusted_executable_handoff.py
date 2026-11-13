"""Live exact-descriptor evidence from the Linux exec permission boundary."""

from __future__ import annotations

import enum
import re
import uuid
from dataclasses import dataclass


TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01 = (
    "ambit.trusted-executable-handoff/v0.1"
)
TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02 = "ambit.trusted-executable-handoff/v0.2"
_SCHEMAS = (TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01, TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_TOKEN = re.compile(r"^[a-z][a-z0-9._:-]*$")
_MAX_U64 = (1 << 64) - 1


class TrustedExecutableHandoffValidationError(ValueError):
    """Raised when live executable handoff evidence is not exact."""


class TrustedExecutableHandoffStatus(str, enum.Enum):
    STOPPED = "stopped"
    FAILED = "failed"


def _integer(value: object, field: str, *, zero: bool = False) -> None:
    minimum = 0 if zero else 1
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value < minimum
        or value > _MAX_U64
    ):
        raise TrustedExecutableHandoffValidationError(f"{field} is invalid")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value or value != value.strip():
        raise TrustedExecutableHandoffValidationError(f"{field} is invalid")


@dataclass(frozen=True)
class TrustedExecutableHandoffContext:
    """Immutable scope and producer identity for one live capture."""

    run_id: str
    source_host: str
    boot_id: str
    producer_instance_id: str
    target_cgroup_path: str
    scope_match: str
    watched_mounts: tuple[str, ...]
    trust_domain: str
    schema_version: str = TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01
    mark_scope: str = "mount"

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedExecutableHandoffValidationError(
                "unsupported executable handoff schema"
            )
        if self.mark_scope not in ('mount', 'filesystem') or (
            self.schema_version == TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01 and self.mark_scope != 'mount'
        ):
            raise TrustedExecutableHandoffValidationError("executable handoff watch scope is invalid")
        for value, field in (
            (self.run_id, "run_id"),
            (self.source_host, "source_host"),
            (self.producer_instance_id, "producer_instance_id"),
        ):
            _text(value, field)
        try:
            if str(uuid.UUID(self.boot_id)) != self.boot_id:
                raise ValueError
        except (ValueError, AttributeError) as exc:
            raise TrustedExecutableHandoffValidationError(
                "boot_id is invalid"
            ) from exc
        if (
            not isinstance(self.target_cgroup_path, str)
            or not self.target_cgroup_path.startswith("/")
            or self.target_cgroup_path == "/"
            or self.target_cgroup_path.endswith("/")
            or "//" in self.target_cgroup_path
            or any(
                part in {"", ".", ".."}
                for part in self.target_cgroup_path.split("/")[1:]
            )
            or self.scope_match not in {"exact", "target_and_descendants"}
            or not isinstance(self.watched_mounts, tuple)
            or not self.watched_mounts
            or any(
                not isinstance(item, str)
                for item in self.watched_mounts
            )
            or tuple(sorted(set(self.watched_mounts))) != self.watched_mounts
            or any(
                not item.startswith("/")
                or (item != "/" and item.endswith("/"))
                or "//" in item
                or any(part in {".", ".."} for part in item.split("/"))
                for item in self.watched_mounts
            )
            or not isinstance(self.trust_domain, str)
            or _TOKEN.fullmatch(self.trust_domain) is None
        ):
            raise TrustedExecutableHandoffValidationError(
                "executable handoff context is invalid"
            )


@dataclass(frozen=True)
class TrustedExecutableHandleObservation:
    """Digest and identity of the exact descriptor supplied by fanotify."""

    producer_instance_id: str
    event_sequence: int
    observed_boot_ns: int
    caller_tgid: int
    caller_start_ticks: int
    caller_cgroup_path: str
    caller_cgroup_id: int
    mount_namespace_inode: int
    mount_id: int
    device_major: int
    device_minor: int
    inode: int
    inode_generation: int
    file_size: int
    ctime_ns: int
    observed_descriptor_path: bytes
    executable_sha256: str
    response: str
    schema_version: str = TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedExecutableHandoffValidationError("unsupported executable handoff schema")
        _text(self.producer_instance_id, "producer_instance_id")
        for value, field, zero in (
            (self.event_sequence, "event_sequence", False),
            (self.observed_boot_ns, "observed_boot_ns", True),
            (self.caller_tgid, "caller_tgid", False),
            (self.caller_start_ticks, "caller_start_ticks", False),
            (self.caller_cgroup_id, "caller_cgroup_id", False),
            (self.mount_namespace_inode, "mount_namespace_inode", False),
            (self.mount_id, "mount_id", False),
            (self.device_major, "device_major", True),
            (self.device_minor, "device_minor", True),
            (self.inode, "inode", False),
            (self.inode_generation, "inode_generation", True),
            (self.file_size, "file_size", True),
            (self.ctime_ns, "ctime_ns", True),
        ):
            _integer(value, field, zero=zero)
        if (
            not isinstance(self.caller_cgroup_path, str)
            or not self.caller_cgroup_path.startswith("/")
            or self.caller_cgroup_path == "/"
            or self.caller_cgroup_path.endswith("/")
            or "//" in self.caller_cgroup_path
            or any(
                part in {"", ".", ".."}
                for part in self.caller_cgroup_path.split("/")[1:]
            )
            or not isinstance(self.observed_descriptor_path, bytes)
            or not self.observed_descriptor_path
            or b"\x00" in self.observed_descriptor_path
            or not isinstance(self.executable_sha256, str)
            or _SHA256.fullmatch(self.executable_sha256) is None
            or self.response != "allow-requested-after-durable-observation"
        ):
            raise TrustedExecutableHandoffValidationError(
                "executable handle observation is invalid"
            )


@dataclass(frozen=True)
class TrustedExecutableHandoffTerminal:
    """Complete event, decision, loss, and failure accounting."""

    producer_instance_id: str
    status: TrustedExecutableHandoffStatus
    events_received: int
    permission_events: int
    queue_overflows: int
    unexpected_events: int
    scope_matched: int
    scope_unmatched: int
    scope_failures: int
    digests_succeeded: int
    observations_written: int
    observation_failures: int
    allow_responses: int
    deny_responses: int
    response_failures: int
    runtime_failures: int
    error_code: str | None
    schema_version: str = TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version not in _SCHEMAS:
            raise TrustedExecutableHandoffValidationError("unsupported executable handoff schema")
        _text(self.producer_instance_id, "producer_instance_id")
        if not isinstance(self.status, TrustedExecutableHandoffStatus):
            raise TrustedExecutableHandoffValidationError(
                "executable handoff status is invalid"
            )
        for field in (
            "events_received",
            "permission_events",
            "queue_overflows",
            "unexpected_events",
            "scope_matched",
            "scope_unmatched",
            "scope_failures",
            "digests_succeeded",
            "observations_written",
            "observation_failures",
            "allow_responses",
            "deny_responses",
            "response_failures",
            "runtime_failures",
        ):
            _integer(getattr(self, field), field, zero=True)
        if (
            self.events_received
            != self.permission_events
            + self.queue_overflows
            + self.unexpected_events
            or self.permission_events
            != self.scope_matched
            + self.scope_unmatched
            + self.scope_failures
            or self.scope_matched
            != self.observations_written + self.observation_failures
            or self.digests_succeeded < self.observations_written
            or self.digests_succeeded
            > self.observations_written + self.observation_failures
            or self.permission_events + self.unexpected_events
            != self.allow_responses
            + self.deny_responses
            + self.response_failures
        ):
            raise TrustedExecutableHandoffValidationError(
                "executable handoff counters disagree"
            )
        clean = (
            self.queue_overflows == 0
            and self.unexpected_events == 0
            and self.scope_failures == 0
            and self.observation_failures == 0
            and self.response_failures == 0
            and self.runtime_failures == 0
            and self.deny_responses == 0
            and self.digests_succeeded == self.scope_matched
            and self.observations_written == self.scope_matched
            and self.allow_responses == self.permission_events
        )
        if (
            (clean and (
                self.status is not TrustedExecutableHandoffStatus.STOPPED
                or self.error_code is not None
            ))
            or (not clean and (
                self.status is not TrustedExecutableHandoffStatus.FAILED
                or not isinstance(self.error_code, str)
                or _TOKEN.fullmatch(self.error_code) is None
            ))
        ):
            raise TrustedExecutableHandoffValidationError(
                "executable handoff terminal disposition disagrees"
            )
