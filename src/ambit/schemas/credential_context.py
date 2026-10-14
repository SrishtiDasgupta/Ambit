"""Privacy-bounded credential carrier annotations for the production bundle."""

from __future__ import annotations

import enum
import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone


CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01 = "ambit.credential-context-snapshot/v0.1"
CREDENTIAL_SUBJECT_IDENTITY_SCHEMA_V01 = "ambit.credential-subject-identity/v0.1"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PROCESS_LIFETIME_ID = re.compile(r"^process-lifetime-sha256:[0-9a-f]{64}$")
_RECORD_ID = re.compile(r"^record-sha256:[0-9a-f]{64}$")
_LABEL = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class CredentialContextValidationError(ValueError):
    """Raised when credential context is unsafe, incomplete, or inconsistent."""


class CredentialCarrierKind(str, enum.Enum):
    ENVIRONMENT_VARIABLE = "environment-variable"
    FILESYSTEM_OBJECT = "filesystem-object"
    UNIX_SOCKET = "unix-socket"
    NETWORK_ENDPOINT = "network-endpoint"


class CredentialClass(str, enum.Enum):
    SERVICE_TOKEN = "service-token"
    PRIVATE_KEY = "private-key"
    CLIENT_CERTIFICATE = "client-certificate"
    AUTHENTICATION_CONFIG = "authentication-config"
    DELEGATED_CREDENTIAL = "delegated-credential"


class CredentialExposure(str, enum.Enum):
    PRESENT = "present"
    INHERITED = "inherited"
    EXPOSED = "exposed"


class CredentialVisibility(str, enum.Enum):
    PROCESS_ENVIRONMENT = "process-environment"
    FILESYSTEM_SCOPE = "filesystem-scope"
    LOCAL_SOCKET_SCOPE = "local-socket-scope"
    NETWORK_SCOPE = "network-scope"


def _positive(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise CredentialContextValidationError(f"{field} must be positive")


def _nonnegative(value: object, field: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CredentialContextValidationError(f"{field} must be non-negative")


def _text(value: object, field: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise CredentialContextValidationError(f"{field} must be non-empty text")


def _digest(value: object, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise CredentialContextValidationError(f"{field} must be SHA-256")


def derive_process_lifetime_identity(
    *, boot_id: str, tgid: int, process_start_ticks: int
) -> str:
    """Derive a production-native identity from kernel process-lifetime facts."""

    try:
        parsed = uuid.UUID(boot_id)
    except (TypeError, ValueError) as exc:
        raise CredentialContextValidationError(
            "boot_id must be a canonical UUID"
        ) from exc
    if str(parsed) != boot_id:
        raise CredentialContextValidationError("boot_id must be a canonical UUID")
    _positive(tgid, "tgid")
    _positive(process_start_ticks, "process_start_ticks")
    payload = f"{boot_id}\0{tgid}\0{process_start_ticks}".encode("ascii")
    return f"process-lifetime-sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True)
class CredentialSubjectIdentity:
    """Strong task identity to which a carrier annotation applies."""

    boot_id: str
    tgid: int
    process_start_ticks: int
    cgroup_id: int
    process_lifetime_identity: str

    def __post_init__(self) -> None:
        try:
            parsed = uuid.UUID(self.boot_id)
        except (TypeError, ValueError) as exc:
            raise CredentialContextValidationError(
                "subject.boot_id must be a canonical UUID"
            ) from exc
        if str(parsed) != self.boot_id:
            raise CredentialContextValidationError(
                "subject.boot_id must be a canonical UUID"
            )
        _positive(self.tgid, "subject.tgid")
        _positive(self.process_start_ticks, "subject.process_start_ticks")
        _positive(self.cgroup_id, "subject.cgroup_id")
        if (
            not isinstance(self.process_lifetime_identity, str)
            or _PROCESS_LIFETIME_ID.fullmatch(self.process_lifetime_identity) is None
        ):
            raise CredentialContextValidationError(
                "subject.process_lifetime_identity is invalid"
            )
        expected = derive_process_lifetime_identity(
            boot_id=self.boot_id,
            tgid=self.tgid,
            process_start_ticks=self.process_start_ticks,
        )
        if self.process_lifetime_identity != expected:
            raise CredentialContextValidationError(
                "subject.process_lifetime_identity disagrees with lifetime facts"
            )


@dataclass(frozen=True)
class CredentialCarrierAnnotation:
    """One sensitivity label attached to a carrier, never a second operation."""

    sequence: int
    subject: CredentialSubjectIdentity
    carrier_label: str
    carrier_kind: CredentialCarrierKind
    credential_class: CredentialClass
    exposure: CredentialExposure
    visibility: CredentialVisibility
    source_record_id: str | None
    observed_at_monotonic_ns: int

    def __post_init__(self) -> None:
        _positive(self.sequence, "sequence")
        if not isinstance(self.subject, CredentialSubjectIdentity):
            raise CredentialContextValidationError("subject is invalid")
        if (
            not isinstance(self.carrier_label, str)
            or _LABEL.fullmatch(self.carrier_label) is None
        ):
            raise CredentialContextValidationError(
                "carrier_label must be a declared safe label"
            )
        if not isinstance(self.carrier_kind, CredentialCarrierKind):
            raise CredentialContextValidationError("carrier_kind is invalid")
        if not isinstance(self.credential_class, CredentialClass):
            raise CredentialContextValidationError("credential_class is invalid")
        if not isinstance(self.exposure, CredentialExposure):
            raise CredentialContextValidationError("exposure is invalid")
        if not isinstance(self.visibility, CredentialVisibility):
            raise CredentialContextValidationError("visibility is invalid")
        _nonnegative(self.observed_at_monotonic_ns, "observed_at_monotonic_ns")

        visibility = {
            CredentialCarrierKind.ENVIRONMENT_VARIABLE: (
                CredentialVisibility.PROCESS_ENVIRONMENT
            ),
            CredentialCarrierKind.FILESYSTEM_OBJECT: (
                CredentialVisibility.FILESYSTEM_SCOPE
            ),
            CredentialCarrierKind.UNIX_SOCKET: CredentialVisibility.LOCAL_SOCKET_SCOPE,
            CredentialCarrierKind.NETWORK_ENDPOINT: CredentialVisibility.NETWORK_SCOPE,
        }[self.carrier_kind]
        if self.visibility is not visibility:
            raise CredentialContextValidationError(
                "visibility disagrees with carrier_kind"
            )
        if (
            self.exposure is CredentialExposure.INHERITED
            and self.carrier_kind is not CredentialCarrierKind.ENVIRONMENT_VARIABLE
        ):
            raise CredentialContextValidationError(
                "only an environment carrier may be inherited"
            )
        if self.carrier_kind is CredentialCarrierKind.ENVIRONMENT_VARIABLE:
            if self.source_record_id is not None:
                raise CredentialContextValidationError(
                    "environment source_record_id must be null"
                )
        elif (
            not isinstance(self.source_record_id, str)
            or _RECORD_ID.fullmatch(self.source_record_id) is None
        ):
            raise CredentialContextValidationError(
                "non-environment source_record_id is invalid"
            )


@dataclass(frozen=True)
class CredentialContextSnapshot:
    """Complete privacy-safe credential annotations for one collection instant."""

    run_id: str
    cluster_name: str
    node_name: str
    snapshot_sequence: int
    captured_at_utc: datetime
    target_cgroup_id: int
    classification_manifest_sha256: str
    subject_identity_sha256: str
    annotations: tuple[CredentialCarrierAnnotation, ...]
    coverage_complete: bool = True
    values_recorded: bool = False
    schema_version: str = CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != CREDENTIAL_CONTEXT_SNAPSHOT_SCHEMA_V01:
            raise CredentialContextValidationError("snapshot schema is unsupported")
        for field in ("run_id", "cluster_name", "node_name"):
            _text(getattr(self, field), field)
        _positive(self.snapshot_sequence, "snapshot_sequence")
        if (
            not isinstance(self.captured_at_utc, datetime)
            or self.captured_at_utc.tzinfo is None
            or self.captured_at_utc.utcoffset()
            != timezone.utc.utcoffset(self.captured_at_utc)
        ):
            raise CredentialContextValidationError("captured_at_utc must use UTC")
        _positive(self.target_cgroup_id, "target_cgroup_id")
        _digest(
            self.classification_manifest_sha256,
            "classification_manifest_sha256",
        )
        _digest(self.subject_identity_sha256, "subject_identity_sha256")
        if self.coverage_complete is not True:
            raise CredentialContextValidationError("coverage_complete must be true")
        if self.values_recorded is not False:
            raise CredentialContextValidationError("values_recorded must be false")
        if not isinstance(self.annotations, tuple) or not all(
            isinstance(item, CredentialCarrierAnnotation) for item in self.annotations
        ):
            raise CredentialContextValidationError("annotations are invalid")
        sequences = [item.sequence for item in self.annotations]
        if sequences != list(range(1, len(sequences) + 1)):
            raise CredentialContextValidationError(
                "annotation accounting must be contiguous and ordered"
            )
        identities = [
            (
                item.subject.process_lifetime_identity,
                item.carrier_label,
                item.exposure,
            )
            for item in self.annotations
        ]
        if len(identities) != len(set(identities)):
            raise CredentialContextValidationError("annotation is duplicated")

