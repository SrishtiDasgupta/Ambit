"""Assemble verified pilot evidence into the generic AMBIT package contract.

The pilot outcome and the generic outcome intentionally remain different artifacts.
Every pilot byte is copied below ``source/pilot``; the generic controls describe the
adapter operation and never rename or reinterpret the pilot outcome.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from .evidence_package_verifier import verify_evidence_package
from .pilot_harness_outcome import PILOT_HARNESS_OUTCOME_SCHEMA_V02
from .pilot_portable_journal import (
    PilotPortableJournalError,
    verify_pilot_portable_journal,
)
from .pilot_portable_workload_completion import (
    PilotPortableWorkloadCompletionError,
    verify_pilot_portable_workload_completion,
)
from .pilot_process_scope_loader import (
    PilotProcessScopeLoaderError,
    VerifiedPilotProcessEvidence,
    load_verified_pilot_process_evidence,
)
from .schemas.evidence_verification import VerificationDisposition
from .schemas.process_sensor_records import ProcessLifecycleEvent
from .schemas.run_artifacts import (
    CollectionStatus,
    ControllerKind,
    ControllerTermination,
    EvidenceArtifact,
    EvidenceManifest,
    EvidenceSourceRole,
    FrozenInput,
    RunOutcome,
    RunPlan,
    TaskResult,
    TraceQuality,
    VersionedReference,
)
from .storage.json_compatibility_manifest import (
    CompatibilityManifestDecodeError,
    encode_compatibility_manifest,
    read_compatibility_manifest,
)
from .storage.json_run_artifacts import (
    sha256_file,
    write_evidence_manifest,
    write_run_outcome,
    write_run_plan,
)


PILOT_SOURCE_VALIDATION_SCHEMA_V01 = "ambit.pilot-source-validation/v0.1"
PILOT_SOURCE_VALIDATION_SCHEMA_V02 = "ambit.pilot-source-validation/v0.2"
PILOT_GENERIC_PACKAGE_ASSEMBLER = VersionedReference(
    "ambit-pilot-generic-package-assembler", "0.1"
)
_INVOCATION_MANIFEST_SCHEMA = "ambit.pilot-harness-invocation-manifest/v0.1"
_INVOCATION_MANIFEST_FIELDS = {
    "evidence_schema_version",
    "files",
    "invocation_identity",
    "invocation_ordinal",
    "invocation_plan_sha256",
    "qualification_disposition",
    "run_id",
    "schema_version",
}
_COPY_CHUNK_SIZE = 1024 * 1024


class PilotGenericPackageError(RuntimeError):
    """Raised when pilot evidence cannot be safely adapted or published."""


@dataclass(frozen=True)
class PilotGenericPackageResult:
    """Identity of one newly published generic package."""

    package_root: Path
    run_id: str
    source_outcome_sha256: str
    source_file_count: int
    evidence_manifest_sha256: str
    invocation_validation: str


@dataclass(frozen=True)
class _SourceFile:
    relative_path: str
    size_bytes: int
    sha256: str


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _timestamp(value: datetime) -> str:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() != timezone.utc.utcoffset(value)
    ):
        raise PilotGenericPackageError("assembled_at_utc must use UTC")
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _read_regular(path: Path, *, maximum: int) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size < 0
            or before.st_size > maximum
        ):
            raise OSError("unsafe file")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            payload = stream.read(maximum + 1)
            after = os.fstat(stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or len(payload) != before.st_size
        ):
            raise OSError("file changed")
        return payload
    except OSError as exc:
        raise PilotGenericPackageError(f"source tree contains an unsafe file: {path}") from exc


def _hash_regular(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    observed_size = 0
    try:
        before = path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe file")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            for chunk in iter(lambda: stream.read(_COPY_CHUNK_SIZE), b""):
                observed_size += len(chunk)
                digest.update(chunk)
            after = os.fstat(stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or observed_size != before.st_size
        ):
            raise OSError("file changed")
    except OSError as exc:
        raise PilotGenericPackageError(f"source tree contains an unsafe file: {path}") from exc
    return observed_size, digest.hexdigest()


def _source_files(root: Path) -> tuple[_SourceFile, ...]:
    files: list[_SourceFile] = []
    try:
        root_metadata = root.lstat()
        if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
            raise OSError("unsafe root")
        for current, directories, filenames in os.walk(root, followlinks=False):
            current_path = Path(current)
            current_metadata = current_path.lstat()
            if stat.S_ISLNK(current_metadata.st_mode) or not stat.S_ISDIR(
                current_metadata.st_mode
            ):
                raise OSError("unsafe directory")
            for directory in directories:
                child = current_path / directory
                child_metadata = child.lstat()
                if stat.S_ISLNK(child_metadata.st_mode) or not stat.S_ISDIR(
                    child_metadata.st_mode
                ):
                    raise OSError("unsafe directory")
            for filename in filenames:
                path = current_path / filename
                relative = path.relative_to(root).as_posix()
                if filename.endswith(".partial") or ".partial." in filename:
                    raise OSError("partial evidence")
                normalized = PurePosixPath(relative)
                if normalized.is_absolute() or ".." in normalized.parts:
                    raise OSError("unsafe path")
                size_bytes, sha256 = _hash_regular(path)
                files.append(_SourceFile(relative, size_bytes, sha256))
    except (OSError, ValueError) as exc:
        raise PilotGenericPackageError("pilot source tree is unsafe or interrupted") from exc
    return tuple(sorted(files, key=lambda item: item.relative_path))


def _require_real_directory_chain(path: Path, context: str) -> None:
    current = path
    while True:
        try:
            metadata = current.lstat()
        except OSError as exc:
            raise PilotGenericPackageError(f"{context} is unavailable") from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise PilotGenericPackageError(f"{context} contains an unsafe directory")
        if current.parent == current:
            return
        current = current.parent


def _json_object(payload: bytes, context: str) -> Mapping[str, Any]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotGenericPackageError(f"{context} is not valid JSON") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise PilotGenericPackageError(f"{context} is not canonical JSON")
    return value


def _validate_invocation(
    root: Path, verified: VerifiedPilotProcessEvidence
) -> str:
    if verified.outcome.schema_version != PILOT_HARNESS_OUTCOME_SCHEMA_V02:
        return "not-applicable-legacy-outcome"
    directories = []
    try:
        for path in root.iterdir():
            metadata = path.lstat()
            if path.name.startswith("apptainer-invocation-") and stat.S_ISDIR(
                metadata.st_mode
            ):
                directories.append(path)
    except OSError as exc:
        raise PilotGenericPackageError("pilot invocation evidence is unavailable") from exc
    if len(directories) != 1:
        raise PilotGenericPackageError(
            "pilot invocation evidence must contain exactly one invocation directory"
        )
    directory = directories[0]
    manifest_path = directory / "manifest.json"
    manifest_payload = _read_regular(manifest_path, maximum=32 * 1024 * 1024)
    if _sha256_bytes(manifest_payload) != verified.outcome.invocation_evidence_sha256:
        raise PilotGenericPackageError("pilot invocation manifest digest is inconsistent")
    manifest = _json_object(manifest_payload, "pilot invocation manifest")
    if set(manifest) != _INVOCATION_MANIFEST_FIELDS:
        raise PilotGenericPackageError("pilot invocation manifest fields are not exact")
    if (
        manifest.get("schema_version") != _INVOCATION_MANIFEST_SCHEMA
        or manifest.get("run_id") != verified.outcome.run_id
        or manifest.get("qualification_disposition") != "qualified"
        or not isinstance(manifest.get("invocation_identity"), str)
        or not manifest["invocation_identity"]
    ):
        raise PilotGenericPackageError("pilot invocation qualification is invalid")
    entries = manifest.get("files")
    if not isinstance(entries, list):
        raise PilotGenericPackageError("pilot invocation manifest file index is invalid")
    declared: set[str] = set()
    for item in entries:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "size_bytes"}:
            raise PilotGenericPackageError("pilot invocation manifest entry is invalid")
        relative = item.get("path")
        normalized = PurePosixPath(relative) if isinstance(relative, str) else None
        if (
            normalized is None
            or not relative
            or normalized.is_absolute()
            or ".." in normalized.parts
            or relative != normalized.as_posix()
            or relative in declared
        ):
            raise PilotGenericPackageError("pilot invocation manifest path is invalid")
        size_bytes, sha256 = _hash_regular(directory.joinpath(*normalized.parts))
        if size_bytes != item.get("size_bytes") or sha256 != item.get("sha256"):
            raise PilotGenericPackageError("pilot invocation evidence digest is inconsistent")
        declared.add(relative)
    actual = {
        item.relative_to(directory).as_posix()
        for item in directory.rglob("*")
        if item.is_file() and not item.is_symlink()
    }
    if actual != declared | {"manifest.json"}:
        raise PilotGenericPackageError("pilot invocation evidence is not fully indexed")
    return "verified-qualified"


def _source_role(relative_path: str) -> EvidenceSourceRole:
    first = PurePosixPath(relative_path).parts[0]
    if first in {
        "collector-active",
        "collector-terminal",
        "collector-terminal-set.json",
        "filesystem-collector",
    }:
        return EvidenceSourceRole.ACTIVE_SENSOR
    if first.startswith("apptainer-invocation-"):
        return EvidenceSourceRole.CONTAINER_RUNTIME
    if first == "journal":
        return EvidenceSourceRole.CONTROLLER_JOURNAL
    if first in {"preflight", "job-verification", "step-verification"} or first.startswith(
        "slurm-accounting"
    ):
        return EvidenceSourceRole.SCHEDULER
    return EvidenceSourceRole.EXPERIMENT_HARNESS


def _write_new(path: Path, payload: bytes, mode: int = 0o600) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _copy_source(source: Path, destination: Path, expected: _SourceFile) -> None:
    source_path = source.joinpath(*PurePosixPath(expected.relative_path).parts)
    target = destination / "source" / "pilot" / expected.relative_path
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    digest = hashlib.sha256()
    observed_size = 0
    target_descriptor: int | None = None
    try:
        before = source_path.lstat()
        if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe source")
        target_descriptor = os.open(
            target,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o400,
        )
        os.fchmod(target_descriptor, 0o400)
        source_descriptor = os.open(
            source_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        )
        with os.fdopen(source_descriptor, "rb") as source_stream, os.fdopen(
            target_descriptor, "wb", closefd=False
        ) as target_stream:
            for chunk in iter(lambda: source_stream.read(_COPY_CHUNK_SIZE), b""):
                observed_size += len(chunk)
                digest.update(chunk)
                target_stream.write(chunk)
            target_stream.flush()
            os.fsync(target_stream.fileno())
            after = os.fstat(source_stream.fileno())
        if (
            (before.st_dev, before.st_ino, before.st_size)
            != (after.st_dev, after.st_ino, after.st_size)
            or observed_size != before.st_size
            or observed_size != expected.size_bytes
            or digest.hexdigest() != expected.sha256
        ):
            raise OSError("source changed")
    except OSError as exc:
        target.unlink(missing_ok=True)
        raise PilotGenericPackageError(
            "pilot source changed during package assembly"
        ) from exc
    finally:
        if target_descriptor is not None:
            os.close(target_descriptor)


def _validation_payload(
    verified: VerifiedPilotProcessEvidence,
    source_files: tuple[_SourceFile, ...],
    invocation_validation: str,
    assembled_at_utc: datetime,
) -> bytes:
    event_count = sum(
        isinstance(item, ProcessLifecycleEvent) for item in verified.records
    )
    return _canonical(
        {
            "assembled_at_utc": _timestamp(assembled_at_utc),
            "disposition": "validated",
            "invocation_validation": invocation_validation,
            "journal_validation": "verified-complete-outcome-bound",
            "process_event_count": event_count,
            "run_id": verified.outcome.run_id,
            "schema_version": PILOT_SOURCE_VALIDATION_SCHEMA_V02,
            "source_file_count": len(source_files),
            "source_outcome_schema": verified.outcome.schema_version,
            "source_outcome_sha256": verified.run_outcome_sha256,
            "verified_anchor_count": len(verified.verified_anchors),
            "verified_parent_link_count": len(verified.verified_parent_links),
            "workload_completion_validation": "verified-reproduced-outcome-bound",
        }
    )


def _ref(identifier: str, version: str = "0.1") -> VersionedReference:
    return VersionedReference(identifier, version)


def assemble_pilot_generic_package(
    pilot_evidence_root: Path,
    compatibility_manifest_path: Path,
    package_root: Path,
    *,
    assembled_at_utc: datetime,
) -> PilotGenericPackageResult:
    """Validate, copy, index, self-verify, and atomically publish one package."""

    _timestamp(assembled_at_utc)
    source = Path(pilot_evidence_root)
    compatibility_path = Path(compatibility_manifest_path)
    destination = Path(package_root)
    if not source.is_absolute() or not compatibility_path.is_absolute() or not destination.is_absolute():
        raise PilotGenericPackageError("source, compatibility, and package paths must be absolute")
    if destination.exists() or destination.is_symlink():
        raise PilotGenericPackageError("generic package already exists")
    if source == destination or source in destination.parents or destination in source.parents:
        raise PilotGenericPackageError("generic package must be separate from pilot evidence")
    if not destination.parent.is_dir() or destination.parent.is_symlink():
        raise PilotGenericPackageError("generic package parent must be a real directory")
    _require_real_directory_chain(source, "pilot evidence root")
    _require_real_directory_chain(destination.parent, "generic package parent")

    try:
        verified = load_verified_pilot_process_evidence(source)
    except PilotProcessScopeLoaderError as exc:
        raise PilotGenericPackageError("pilot evidence validation failed") from exc
    try:
        verify_pilot_portable_journal(
            source,
            verified.outcome,
            run_outcome_sha256=verified.run_outcome_sha256,
        )
    except PilotPortableJournalError as exc:
        raise PilotGenericPackageError("pilot journal validation failed") from exc
    try:
        verify_pilot_portable_workload_completion(source, verified.outcome)
    except PilotPortableWorkloadCompletionError as exc:
        raise PilotGenericPackageError(
            "pilot workload-completion validation failed"
        ) from exc
    try:
        compatibility = read_compatibility_manifest(compatibility_path)
    except CompatibilityManifestDecodeError as exc:
        raise PilotGenericPackageError("compatibility manifest is invalid") from exc
    if compatibility.run_id != verified.outcome.run_id:
        raise PilotGenericPackageError("compatibility run_id does not match pilot run_id")
    compatibility_payload = _read_regular(
        compatibility_path, maximum=16 * 1024 * 1024
    )
    if compatibility_payload != encode_compatibility_manifest(compatibility):
        raise PilotGenericPackageError("compatibility manifest bytes are not canonical")
    invocation_validation = _validate_invocation(source, verified)
    source_files = _source_files(source)
    if not source_files:
        raise PilotGenericPackageError("pilot source tree contains no evidence")

    lock = destination.parent / f".{destination.name}.assembly.lock"
    partial = destination.parent / f".{destination.name}.{uuid.uuid4().hex}.partial"
    lock_descriptor: int | None = None
    try:
        try:
            lock_descriptor = os.open(
                lock,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
        except FileExistsError as exc:
            raise PilotGenericPackageError("generic package assembly is already active") from exc
        if destination.exists() or destination.is_symlink():
            raise PilotGenericPackageError("generic package already exists")
        partial.mkdir(mode=0o700)
        for item in source_files:
            _copy_source(source, partial, item)
        if _source_files(source) != source_files:
            raise PilotGenericPackageError("pilot source changed during package assembly")
        _write_new(partial / "compatibility-manifest.json", compatibility_payload)

        source_outcome_path = "source/pilot/run-outcome.json"
        plan = RunPlan(
            run_id=verified.outcome.run_id,
            run_label="verified pilot evidence generic package",
            created_at_utc=assembled_at_utc,
            task=_ref("ambit-pilot-evidence-adaptation"),
            contract=_ref("ambit-generic-evidence-package"),
            result_validator=_ref("ambit-pilot-source-validator"),
            controller_kind=ControllerKind.DETERMINISTIC,
            decision_policy=_ref("immutable-source-copy"),
            runtime_profile=_ref("post-harvest-adapter"),
            inputs=(
                FrozenInput(
                    "pilot-run-outcome",
                    source_outcome_path,
                    verified.run_outcome_sha256,
                ),
            ),
            component_versions=(
                PILOT_GENERIC_PACKAGE_ASSEMBLER,
                _ref("ambit-pilot-process-evidence-loader"),
                _ref("ambit-pilot-harness-outcome", verified.outcome.schema_version.rsplit("/", 1)[-1]),
            ),
            experimental_repeat=1,
        )
        write_run_plan(partial / "run-plan.json", plan)

        validation_payload = _validation_payload(
            verified, source_files, invocation_validation, assembled_at_utc
        )
        validation_path = partial / "derived" / "pilot-source-validation.json"
        validation_path.parent.mkdir(mode=0o700)
        _write_new(validation_path, validation_payload, 0o400)
        artifacts = tuple(
            EvidenceArtifact(
                artifact_id=f"pilot-source:{item.relative_path}",
                source=_source_role(item.relative_path),
                relative_path=f"source/pilot/{item.relative_path}",
                collection_status=CollectionStatus.COLLECTED,
                size_bytes=item.size_bytes,
                sha256=item.sha256,
            )
            for item in source_files
        )
        evidence = EvidenceManifest(
            run_id=verified.outcome.run_id,
            sealed_at_utc=assembled_at_utc,
            artifacts=artifacts,
            collector_versions=(
                PILOT_GENERIC_PACKAGE_ASSEMBLER,
                _ref("ambit-pilot-harness", verified.outcome.schema_version.rsplit("/", 1)[-1]),
            ),
        )
        write_evidence_manifest(partial / "evidence-manifest.json", evidence)
        report = EvidenceArtifact(
            artifact_id="pilot-source-validation",
            source=EvidenceSourceRole.VALIDATOR,
            relative_path="derived/pilot-source-validation.json",
            collection_status=CollectionStatus.COLLECTED,
            size_bytes=len(validation_payload),
            sha256=_sha256_bytes(validation_payload),
        )
        outcome = RunOutcome(
            run_id=verified.outcome.run_id,
            created_at_utc=assembled_at_utc,
            controller_termination=ControllerTermination.COMPLETED,
            task_result=TaskResult.PASS,
            trace_quality=TraceQuality.QUALIFIED,
            evidence_manifest_sha256=sha256_file(partial / "evidence-manifest.json"),
            result_validation_report=report,
            producer_versions=(PILOT_GENERIC_PACKAGE_ASSEMBLER,),
        )
        write_run_outcome(partial / "run-outcome.json", outcome)
        package_verification = verify_evidence_package(
            partial,
            verification_id="assembly-self-check",
            verified_at_utc=assembled_at_utc,
        )
        if package_verification.disposition is not VerificationDisposition.VERIFIED:
            raise PilotGenericPackageError(
                "assembled generic package failed its independent self-check"
            )
        os.rename(partial, destination)
        directory = os.open(destination.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except PilotGenericPackageError:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    except (OSError, ValueError, TypeError) as exc:
        shutil.rmtree(partial, ignore_errors=True)
        raise PilotGenericPackageError("generic package assembly failed") from exc
    finally:
        if lock_descriptor is not None:
            os.close(lock_descriptor)
            lock.unlink(missing_ok=True)

    return PilotGenericPackageResult(
        package_root=destination,
        run_id=verified.outcome.run_id,
        source_outcome_sha256=verified.run_outcome_sha256,
        source_file_count=len(source_files),
        evidence_manifest_sha256=sha256_file(destination / "evidence-manifest.json"),
        invocation_validation=invocation_validation,
    )
