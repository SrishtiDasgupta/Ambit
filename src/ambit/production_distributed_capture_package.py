"""Atomic source-bound package for distributed launch coordination."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .production_distributed_capture import (
    assess_production_distributed_readiness,
    assemble_production_distributed_capture_outcome,
    authorize_production_distributed_launch,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.production_distributed_capture import (
    ProductionDistributedCapturePlan,
    ProductionDistributedCaptureOutcome,
    ProductionDistributedLaunchAuthorization,
    ProductionDistributedReadiness,
    ProductionNodeCaptureFailure,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from .storage.json_production_distributed_capture import (
    decode_production_distributed_capture_plan,
    decode_production_distributed_capture_record,
    encode_production_distributed_capture_plan,
    encode_production_distributed_capture_record,
)


PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-distributed-capture-package-provenance/v0.1"
)
PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V02 = (
    "ambit.production-distributed-capture-package-provenance/v0.2"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_IMPLEMENTATION_MODULES = {
    "coordinator": "src.ambit.production_distributed_capture",
    "schema": "src.ambit.schemas.production_distributed_capture",
    "codec": "src.ambit.storage.json_production_distributed_capture",
    "packager": "src.ambit.production_distributed_capture_package",
}


class ProductionDistributedCapturePackageError(ValueError):
    """Raised when a distributed coordination package cannot replay exactly."""


@dataclass(frozen=True)
class ProductionDistributedCaptureImplementationSources:
    coordinator: Path
    coordinator_sha256: str
    schema: Path
    schema_sha256: str
    codec: Path
    codec_sha256: str
    packager: Path
    packager_sha256: str

    def __post_init__(self) -> None:
        for role in _IMPLEMENTATION_MODULES:
            path = getattr(self, role)
            digest = getattr(self, f"{role}_sha256")
            if not isinstance(path, Path) or not path.is_absolute():
                raise ProductionDistributedCapturePackageError(
                    f"{role} path is invalid"
                )
            if not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None:
                raise ProductionDistributedCapturePackageError(
                    f"{role} digest is invalid"
                )


@dataclass(frozen=True)
class ProductionDistributedCapturePackage:
    directory: Path
    plan: ProductionDistributedCapturePlan
    readiness: ProductionDistributedReadiness
    authorization: ProductionDistributedLaunchAuthorization | None
    outcome: ProductionDistributedCaptureOutcome | None


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode("utf-8")


def _regular_bytes(path: Path, label: str) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 64 * 1024 * 1024:
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionDistributedCapturePackageError(
            f"{label} must be a stable readable regular file"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (
        item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionDistributedCapturePackageError(f"{label} changed while read")
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise OSError("short write")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _implementation_payloads(
    sources: ProductionDistributedCaptureImplementationSources,
) -> dict[str, bytes]:
    if not isinstance(sources, ProductionDistributedCaptureImplementationSources):
        raise ProductionDistributedCapturePackageError("implementation sources are invalid")
    result: dict[str, bytes] = {}
    for role, module_name in _IMPLEMENTATION_MODULES.items():
        payload = _regular_bytes(getattr(sources, role), f"{role} implementation")
        if _sha256(payload) != getattr(sources, f"{role}_sha256"):
            raise ProductionDistributedCapturePackageError(
                f"{role} implementation digest disagrees"
            )
        try:
            require_loaded_module_source(module_name=module_name, declared_payload=payload)
        except RuntimeImplementationIdentityError as exc:
            raise ProductionDistributedCapturePackageError(
                f"{role} implementation disagrees with loaded source"
            ) from exc
        result[role] = payload
    return result


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _parse_manifest(payload: bytes) -> dict[str, str]:
    result: dict[str, str] = {}
    try:
        for line in payload.decode("ascii").splitlines():
            digest, name = line.split("  ", 1)
            if _DIGEST.fullmatch(digest) is None or not name or name in result:
                raise ValueError("entry")
            result[name] = digest
    except (UnicodeDecodeError, ValueError) as exc:
        raise ProductionDistributedCapturePackageError("checksum manifest is invalid") from exc
    return result


def _record_sources(
    paths: tuple[Path, ...], expected_type: type[object], label: str
) -> tuple[tuple[object, bytes], ...]:
    result = []
    for path in paths:
        payload = _regular_bytes(path, label)
        record = decode_production_distributed_capture_record(payload)
        if not isinstance(record, expected_type):
            raise ProductionDistributedCapturePackageError(f"{label} has the wrong record type")
        result.append((record, payload))
    return tuple(result)


def verify_production_distributed_capture_package(
    *,
    directory: Path,
    expected_plan_sha256: str,
    implementations: ProductionDistributedCaptureImplementationSources,
) -> ProductionDistributedCapturePackage:
    """Replay membership assessment and authorization from packaged sources."""

    if not isinstance(directory, Path) or not directory.is_absolute() or not directory.is_dir():
        raise ProductionDistributedCapturePackageError("package directory is invalid")
    if _DIGEST.fullmatch(expected_plan_sha256) is None:
        raise ProductionDistributedCapturePackageError("plan digest is invalid")
    implementation_payloads = _implementation_payloads(implementations)
    manifest_payload = _regular_bytes(directory / "SHA256SUMS", "checksum manifest")
    manifest = _parse_manifest(manifest_payload)
    try:
        provenance_payload = _regular_bytes(directory / "provenance.json", "provenance")
        provenance = json.loads(provenance_payload)
        if _canonical(provenance) != provenance_payload:
            raise ValueError("canonical")
        version = provenance.get("schema_version")
        expected_fields = {
            "schema_version", "registrations", "failures", "authorized"
        }
        terminal = version == PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V02
        if terminal:
            expected_fields |= {"terminals", "finished_at_utc"}
        if set(provenance) != expected_fields:
            raise ValueError("fields")
        registrations = tuple(provenance["registrations"])
        failures = tuple(provenance["failures"])
        authorized = provenance["authorized"]
        terminals = tuple(provenance.get("terminals", ()))
        if (
            version not in {
                PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V01,
                PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V02,
            }
            or not isinstance(authorized, bool)
            or tuple(sorted(set(registrations))) != registrations
            or tuple(sorted(set(failures))) != failures
            or tuple(sorted(set(terminals))) != terminals
        ):
            raise ValueError("provenance")
    except (KeyError, TypeError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionDistributedCapturePackageError("provenance is invalid") from exc
    names = {
        "plan.json", "readiness.json", "provenance.json",
        *(f"registrations/{name}.json" for name in registrations),
        *(f"failures/{name}.json" for name in failures),
        *(f"terminals/{name}.json" for name in terminals),
        *(f"implementation/{role}.py" for role in _IMPLEMENTATION_MODULES),
    }
    if authorized:
        names.add("launch-authorization.json")
    if terminal:
        names.add("distributed-capture-outcome.json")
    if set(manifest) != names:
        raise ProductionDistributedCapturePackageError("checksum manifest coverage disagrees")
    payloads = {name: _regular_bytes(directory / name, name) for name in names}
    if any(_sha256(payload) != manifest[name] for name, payload in payloads.items()):
        raise ProductionDistributedCapturePackageError("packaged payload digest disagrees")
    if _manifest(payloads) != manifest_payload:
        raise ProductionDistributedCapturePackageError("checksum manifest is noncanonical")
    for role, expected in implementation_payloads.items():
        if payloads[f"implementation/{role}.py"] != expected:
            raise ProductionDistributedCapturePackageError("preserved implementation disagrees")
    plan_payload = payloads["plan.json"]
    if _sha256(plan_payload) != expected_plan_sha256:
        raise ProductionDistributedCapturePackageError("plan digest disagrees")
    plan = decode_production_distributed_capture_plan(plan_payload)
    ready_records = tuple(
        decode_production_distributed_capture_record(
            payloads[f"registrations/{name}.json"]
        )
        for name in registrations
    )
    failure_records = tuple(
        decode_production_distributed_capture_record(payloads[f"failures/{name}.json"])
        for name in failures
    )
    if not all(isinstance(item, ProductionNodeCaptureReady) for item in ready_records) or not all(
        isinstance(item, ProductionNodeCaptureFailure) for item in failure_records
    ):
        raise ProductionDistributedCapturePackageError("packaged node record type disagrees")
    readiness = decode_production_distributed_capture_record(payloads["readiness.json"])
    if not isinstance(readiness, ProductionDistributedReadiness):
        raise ProductionDistributedCapturePackageError("packaged readiness has the wrong type")
    recomputed = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=expected_plan_sha256,
        registrations=ready_records,
        failures=failure_records,
        assessed_at_utc=readiness.assessed_at_utc,
    )
    if encode_production_distributed_capture_record(recomputed) != payloads["readiness.json"]:
        raise ProductionDistributedCapturePackageError("recomputed readiness disagrees")
    authorization = None
    if authorized:
        authorization = authorize_production_distributed_launch(plan, recomputed)
        if encode_production_distributed_capture_record(authorization) != payloads[
            "launch-authorization.json"
        ]:
            raise ProductionDistributedCapturePackageError("recomputed authorization disagrees")
    elif recomputed.authorized:
        raise ProductionDistributedCapturePackageError("authorization was omitted for a ready allocation")
    outcome = None
    if terminal:
        if authorization is None:
            raise ProductionDistributedCapturePackageError(
                "terminal package lacks launch authorization"
            )
        terminal_records = tuple(
            decode_production_distributed_capture_record(
                payloads[f"terminals/{name}.json"]
            )
            for name in terminals
        )
        if not all(
            isinstance(item, ProductionNodeCaptureTerminal)
            for item in terminal_records
        ):
            raise ProductionDistributedCapturePackageError(
                "packaged terminal record type disagrees"
            )
        observed_outcome = decode_production_distributed_capture_record(
            payloads["distributed-capture-outcome.json"]
        )
        if not isinstance(observed_outcome, ProductionDistributedCaptureOutcome):
            raise ProductionDistributedCapturePackageError(
                "packaged outcome has the wrong type"
            )
        outcome = assemble_production_distributed_capture_outcome(
            plan=plan,
            authorization=authorization,
            authorization_sha256=_sha256(
                payloads["launch-authorization.json"]
            ),
            terminals=terminal_records,
            finished_at_utc=observed_outcome.finished_at_utc,
        )
        if encode_production_distributed_capture_record(outcome) != payloads[
            "distributed-capture-outcome.json"
        ]:
            raise ProductionDistributedCapturePackageError(
                "recomputed distributed outcome disagrees"
            )
        if provenance["finished_at_utc"] != outcome.finished_at_utc.isoformat(
            timespec="microseconds"
        ).replace("+00:00", "Z"):
            raise ProductionDistributedCapturePackageError(
                "terminal provenance time disagrees"
            )
    return ProductionDistributedCapturePackage(
        directory, plan, recomputed, authorization, outcome
    )


def materialize_production_distributed_capture_package(
    *,
    plan_path: Path,
    expected_plan_sha256: str,
    registration_paths: tuple[Path, ...],
    failure_paths: tuple[Path, ...],
    terminal_paths: tuple[Path, ...] = (),
    observed_authorization_path: Path | None = None,
    implementations: ProductionDistributedCaptureImplementationSources,
    assessed_at_utc: datetime,
    finished_at_utc: datetime | None = None,
    destination: Path,
) -> ProductionDistributedCapturePackage:
    """Publish only after source-bound replay succeeds in staging."""

    if not isinstance(destination, Path) or not destination.is_absolute() or destination == Path("/"):
        raise ProductionDistributedCapturePackageError("destination is invalid")
    staging = destination.with_name(destination.name + ".partial")
    if destination.exists() or destination.is_symlink() or staging.exists() or staging.is_symlink():
        raise FileExistsError("distributed capture package destination already exists")
    plan_payload = _regular_bytes(plan_path, "plan")
    if _sha256(plan_payload) != expected_plan_sha256:
        raise ProductionDistributedCapturePackageError("plan digest disagrees")
    plan = decode_production_distributed_capture_plan(plan_payload)
    ready_sources = _record_sources(registration_paths, ProductionNodeCaptureReady, "registration")
    failure_sources = _record_sources(failure_paths, ProductionNodeCaptureFailure, "failure")
    ready_records = tuple(item[0] for item in ready_sources)
    failed_records = tuple(item[0] for item in failure_sources)
    terminal_sources = _record_sources(
        terminal_paths, ProductionNodeCaptureTerminal, "terminal"
    )
    readiness = assess_production_distributed_readiness(
        plan=plan, plan_sha256=expected_plan_sha256,
        registrations=ready_records, failures=failed_records,
        assessed_at_utc=assessed_at_utc,
    )
    authorization = authorize_production_distributed_launch(plan, readiness) if readiness.authorized else None
    if observed_authorization_path is not None:
        observed_payload = _regular_bytes(
            observed_authorization_path, "observed authorization"
        )
        observed_authorization = decode_production_distributed_capture_record(
            observed_payload
        )
        if (
            authorization is None
            or not isinstance(
                observed_authorization,
                ProductionDistributedLaunchAuthorization,
            )
            or observed_payload
            != encode_production_distributed_capture_record(authorization)
        ):
            raise ProductionDistributedCapturePackageError(
                "observed authorization disagrees"
            )
    implementation_payloads = _implementation_payloads(implementations)
    payloads: dict[str, bytes] = {
        "plan.json": encode_production_distributed_capture_plan(plan),
        "readiness.json": encode_production_distributed_capture_record(readiness),
    }
    registration_names = tuple(sorted(item[0].node_name for item in ready_sources))
    failure_names = tuple(sorted(item[0].node_name for item in failure_sources))
    if len(set(registration_names)) != len(registration_names) or len(set(failure_names)) != len(failure_names):
        raise ProductionDistributedCapturePackageError("node source is duplicated")
    for record, payload in ready_sources:
        payloads[f"registrations/{record.node_name}.json"] = payload
    for record, payload in failure_sources:
        payloads[f"failures/{record.node_name}.json"] = payload
    for role, payload in implementation_payloads.items():
        payloads[f"implementation/{role}.py"] = payload
    if authorization is not None:
        payloads["launch-authorization.json"] = encode_production_distributed_capture_record(authorization)
    terminal_names = tuple(
        sorted(item[0].node_name for item in terminal_sources)
    )
    if len(set(terminal_names)) != len(terminal_names):
        raise ProductionDistributedCapturePackageError(
            "terminal node source is duplicated"
        )
    for record, payload in terminal_sources:
        payloads[f"terminals/{record.node_name}.json"] = payload
    outcome = None
    if terminal_sources:
        if authorization is None or finished_at_utc is None:
            raise ProductionDistributedCapturePackageError(
                "terminal package requires authorization and finish time"
            )
        outcome = assemble_production_distributed_capture_outcome(
            plan=plan,
            authorization=authorization,
            authorization_sha256=_sha256(
                payloads["launch-authorization.json"]
            ),
            terminals=tuple(item[0] for item in terminal_sources),
            finished_at_utc=finished_at_utc,
        )
        payloads["distributed-capture-outcome.json"] = (
            encode_production_distributed_capture_record(outcome)
        )
    payloads["provenance.json"] = _canonical(
        {
            "schema_version": (
                PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V02
                if terminal_sources
                else PRODUCTION_DISTRIBUTED_CAPTURE_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "registrations": list(registration_names),
            "failures": list(failure_names),
            "authorized": authorization is not None,
            **(
                {
                    "terminals": list(terminal_names),
                    "finished_at_utc": outcome.finished_at_utc.isoformat(
                        timespec="microseconds"
                    ).replace("+00:00", "Z"),
                }
                if outcome is not None
                else {}
            ),
        }
    )
    staging.mkdir(mode=0o700)
    try:
        (staging / "registrations").mkdir(mode=0o700)
        (staging / "failures").mkdir(mode=0o700)
        (staging / "implementation").mkdir(mode=0o700)
        if terminal_sources:
            (staging / "terminals").mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write(staging / name, payload)
        _write(staging / "SHA256SUMS", _manifest(payloads))
        verify_production_distributed_capture_package(
            directory=staging,
            expected_plan_sha256=expected_plan_sha256,
            implementations=implementations,
        )
        staging.rename(destination)
    except BaseException:
        raise
    return verify_production_distributed_capture_package(
        directory=destination,
        expected_plan_sha256=expected_plan_sha256,
        implementations=implementations,
    )
