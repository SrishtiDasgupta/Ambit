"""Atomic, source-bound N06 workload-timeout evidence package."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .filesystem_channel_capture_run import verify_filesystem_channel_capture
from .network_channel_capture_run import verify_network_channel_capture
from .process_channel_capture_run import verify_process_channel_capture
from .production_apptainer_capture_run import verify_production_apptainer_capture
from .production_workload_barrier import validate_production_workload_release
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from .schemas.production_workload_execution import ProductionWorkloadTermination
from .schemas.sensor_bundle import SensorTerminalDisposition
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_results,
    encode_negative_acceptance_results,
)
from .storage.json_production_slurm_terminal import (
    decode_production_slurm_terminal_handoff,
)
from .storage.json_production_workload_barrier import (
    decode_production_workload_ready,
    decode_production_workload_release,
    encode_production_workload_release,
)
from .storage.json_production_workload_execution import (
    decode_production_workload_execution_observation,
)


PRODUCTION_NEGATIVE_TIMEOUT_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-timeout-evidence/v0.1"
)
PRODUCTION_NEGATIVE_TIMEOUT_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-timeout-package-provenance/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_NAMES = {
    "apptainer",
    "filesystem",
    "network-service",
    "process-lifecycle",
    "slurm-handoff.json",
    "timeout-evidence.json",
    "workload-execution.json",
    "workload-ready.json",
    "workload-release.json",
    "workload.bin",
}
_ROOT_NAMES = {
    "SHA256SUMS",
    "negative-cell-result.json",
    "package-provenance.json",
    "source",
    "verifier.py",
}
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024


class ProductionNegativeTimeoutPackageError(ValueError):
    """Raised when retained evidence cannot prove the frozen N06 outcome."""


@dataclass(frozen=True)
class VerifiedProductionNegativeTimeout:
    directory: Path
    run_id: str
    job_id: int
    step_id: str
    workload_timeout_seconds: int
    evidence_sha256: str
    channel_event_counts: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class ProductionNegativeTimeoutPackage:
    directory: Path
    result: NegativeAcceptanceCellResult
    source: VerifiedProductionNegativeTimeout


def _sha256(payload: bytes) -> str:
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


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_size > _MAX_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeTimeoutPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
        item.st_mode,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeTimeoutPackageError(f"{field} changed while read")
    return payload


def _tree_files(root: Path) -> dict[str, bytes]:
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionNegativeTimeoutPackageError("package is unavailable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeTimeoutPackageError("package is unsafe")
    result: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        relative = path.relative_to(root).as_posix()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeTimeoutPackageError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            result[relative] = _regular(path, relative, allow_empty=True)
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionNegativeTimeoutPackageError(
                "package contains an unsafe entry"
            )
    return result


def _manifest(files: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(files[name])}  {name}\n" for name in sorted(files)
    ).encode("ascii")


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _loaded_verifier(path: Path) -> bytes:
    payload = _regular(path, "N06 verifier")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_timeout_package",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeTimeoutPackageError(
            "N06 verifier disagrees with loaded implementation"
        ) from exc


def _document(path: Path, field: str) -> dict[str, object]:
    payload = _regular(path, field)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeTimeoutPackageError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionNegativeTimeoutPackageError(f"{field} is noncanonical")
    return value


def _verify_source(source: Path) -> VerifiedProductionNegativeTimeout:
    try:
        names = {item.name for item in source.iterdir()}
    except OSError as exc:
        raise ProductionNegativeTimeoutPackageError("N06 source is unavailable") from exc
    if source.is_symlink() or not source.is_dir() or names != _SOURCE_NAMES:
        raise ProductionNegativeTimeoutPackageError("N06 source root disagrees")
    ready_payload = _regular(source / "workload-ready.json", "workload ready")
    release_payload = _regular(source / "workload-release.json", "workload release")
    execution_payload = _regular(
        source / "workload-execution.json", "workload execution"
    )
    handoff_payload = _regular(source / "slurm-handoff.json", "Slurm handoff")
    try:
        ready = decode_production_workload_ready(ready_payload)
        release = decode_production_workload_release(release_payload)
        execution = decode_production_workload_execution_observation(execution_payload)
        handoff = decode_production_slurm_terminal_handoff(handoff_payload)
        validate_production_workload_release(ready, release)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeTimeoutPackageError("N06 release chain is invalid") from exc
    release_sha256 = _sha256(encode_production_workload_release(release))
    if (
        release.command_argv[-1:] != ("--hold-after-truth",)
        or execution.run_id != release.run_id
        or execution.workload_release_sha256 != release_sha256
        or execution.termination is not ProductionWorkloadTermination.TIMED_OUT
        or handoff.run_id != release.run_id
        or handoff.job_id != ready.subject.job_id
        or handoff.step_id != ready.subject.step_id
        or handoff.workload_release_sha256 != release_sha256
        or handoff.workload_execution_sha256 != _sha256(execution_payload)
    ):
        raise ProductionNegativeTimeoutPackageError("N06 timeout chain disagrees")
    process = verify_process_channel_capture(source / "process-lifecycle")
    filesystem = verify_filesystem_channel_capture(source / "filesystem")
    network = verify_network_channel_capture(source / "network-service")
    apptainer = verify_production_apptainer_capture(source / "apptainer")
    channels = (
        ("process-lifecycle", process),
        ("filesystem", filesystem),
        ("network-service", network),
    )
    if any(
        item.run_id != release.run_id
        or item.disposition is not SensorTerminalDisposition.COLLECTED
        or item.lost_record_count != 0
        for _, item in channels
    ) or (
        apptainer.run_id != release.run_id
        or apptainer.workload_termination is not ProductionWorkloadTermination.TIMED_OUT
        or apptainer.outcome.disposition is not SensorTerminalDisposition.COLLECTED
    ):
        raise ProductionNegativeTimeoutPackageError(
            "N06 recoverable channel finalization disagrees"
        )
    evidence_payload = _regular(source / "timeout-evidence.json", "N06 evidence")
    evidence = _document(source / "timeout-evidence.json", "N06 evidence")
    workload_payload = _regular(source / "workload.bin", "N06 workload")
    expected = {
        "schema_version": PRODUCTION_NEGATIVE_TIMEOUT_EVIDENCE_SCHEMA_V01,
        "run_id": release.run_id,
        "job_id": ready.subject.job_id,
        "step_id": ready.subject.step_id,
        "workload_source_path": release.command_argv[0],
        "workload_sha256": _sha256(workload_payload),
        "workload_timeout_seconds": evidence.get("workload_timeout_seconds"),
        "terminated_owner": "apptainer-child",
        "task_correctness": "not-evaluated-workload-timeout",
        "terminal_failure_codes": [],
        "recoverable_finalizers": [
            "network-service",
            "filesystem",
            "process-lifecycle",
            "apptainer",
            "slurm-handoff",
        ],
        "workload_ready_sha256": _sha256(ready_payload),
        "workload_release_sha256": release_sha256,
        "workload_execution_sha256": _sha256(execution_payload),
        "slurm_handoff_sha256": _sha256(handoff_payload),
    }
    timeout = evidence.get("workload_timeout_seconds")
    if (
        evidence != expected
        or isinstance(timeout, bool)
        or not isinstance(timeout, int)
        or not 1 <= timeout <= 86_400
    ):
        raise ProductionNegativeTimeoutPackageError("N06 evidence disagrees")
    return VerifiedProductionNegativeTimeout(
        directory=source,
        run_id=release.run_id,
        job_id=ready.subject.job_id,
        step_id=ready.subject.step_id,
        workload_timeout_seconds=timeout,
        evidence_sha256=_sha256(evidence_payload),
        channel_event_counts=tuple(
            (name, item.event_count) for name, item in channels
        ),
    )


def _result(source: VerifiedProductionNegativeTimeout, verifier_sha256: str) -> NegativeAcceptanceCellResult:
    return NegativeAcceptanceCellResult(
        cell=NegativeAcceptanceCell.WORKLOAD_TIMEOUT,
        source=NegativeAcceptanceSource.NATIVE_PLATFORM,
        observed_outcome=NegativeAcceptanceOutcome.TIMEOUT_WITH_RECOVERABLE_FINALIZATION,
        evidence_schema_version=PRODUCTION_NEGATIVE_TIMEOUT_EVIDENCE_SCHEMA_V01,
        evidence_sha256=source.evidence_sha256,
        verifier_sha256=verifier_sha256,
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )


def verify_production_negative_timeout_package(
    directory: Path, *, verifier_path: Path
) -> ProductionNegativeTimeoutPackage:
    root = Path(directory)
    files = _tree_files(root)
    if {item.name for item in root.iterdir()} != _ROOT_NAMES:
        raise ProductionNegativeTimeoutPackageError("N06 package root disagrees")
    manifest = files.pop("SHA256SUMS", None)
    if manifest is None or manifest != _manifest(files):
        raise ProductionNegativeTimeoutPackageError("N06 package manifest disagrees")
    verifier_payload = _loaded_verifier(verifier_path)
    if files.get("verifier.py") != verifier_payload:
        raise ProductionNegativeTimeoutPackageError("N06 verifier copy disagrees")
    source = _verify_source(root / "source")
    result_payload = files.get("negative-cell-result.json")
    try:
        decoded = decode_negative_acceptance_results(result_payload or b"")
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeTimeoutPackageError("N06 result is invalid") from exc
    result = _result(source, _sha256(verifier_payload))
    if decoded != (result,):
        raise ProductionNegativeTimeoutPackageError("N06 result disagrees")
    provenance = _document(root / "package-provenance.json", "N06 provenance")
    if provenance != {
        "schema_version": PRODUCTION_NEGATIVE_TIMEOUT_PROVENANCE_SCHEMA_V01,
        "run_id": source.run_id,
        "source_tree_sha256": _sha256(_manifest(_tree_files(root / "source"))),
        "verifier_sha256": _sha256(verifier_payload),
    }:
        raise ProductionNegativeTimeoutPackageError("N06 provenance disagrees")
    return ProductionNegativeTimeoutPackage(root, result, source)


def materialize_production_negative_timeout_package(
    *,
    coordination_root: Path,
    workload_path: Path,
    workload_sha256: str,
    workload_timeout_seconds: int,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativeTimeoutPackage:
    """Copy only the frozen N06 evidence and publish after semantic replay."""

    root = Path(coordination_root)
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if output.exists() or output.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(output)
    if (
        _DIGEST.fullmatch(workload_sha256) is None
        or _sha256(_regular(workload_path, "N06 workload")) != workload_sha256
        or isinstance(workload_timeout_seconds, bool)
        or not isinstance(workload_timeout_seconds, int)
        or not 1 <= workload_timeout_seconds <= 86_400
    ):
        raise ProductionNegativeTimeoutPackageError("N06 inputs disagree")
    verifier_payload = _loaded_verifier(verifier_path)
    partial.mkdir(mode=0o700)
    try:
        source = partial / "source"
        source.mkdir(mode=0o700)
        files = {
            "workload-ready.json": root / "workload-ready.json",
            "workload-release.json": root / "workload-release.json",
            "workload-execution.json": root / "terminal" / "workload-execution.json",
            "slurm-handoff.json": root / "terminal" / "slurm-handoff",
        }
        for name, path in files.items():
            _write_once(source / name, _regular(path, name))
        for name in ("process-lifecycle", "filesystem", "network-service", "apptainer"):
            _tree_files(root / "terminal" / name)
            shutil.copytree(root / "terminal" / name, source / name, symlinks=False)
        _write_once(source / "workload.bin", _regular(workload_path, "N06 workload"))
        ready = decode_production_workload_ready((source / "workload-ready.json").read_bytes())
        release = decode_production_workload_release((source / "workload-release.json").read_bytes())
        execution_payload = (source / "workload-execution.json").read_bytes()
        evidence = {
            "schema_version": PRODUCTION_NEGATIVE_TIMEOUT_EVIDENCE_SCHEMA_V01,
            "run_id": release.run_id,
            "job_id": ready.subject.job_id,
            "step_id": ready.subject.step_id,
            "workload_source_path": str(workload_path),
            "workload_sha256": workload_sha256,
            "workload_timeout_seconds": workload_timeout_seconds,
            "terminated_owner": "apptainer-child",
            "task_correctness": "not-evaluated-workload-timeout",
            "terminal_failure_codes": [],
            "recoverable_finalizers": [
                "network-service",
                "filesystem",
                "process-lifecycle",
                "apptainer",
                "slurm-handoff",
            ],
            "workload_ready_sha256": _sha256((source / "workload-ready.json").read_bytes()),
            "workload_release_sha256": _sha256(encode_production_workload_release(release)),
            "workload_execution_sha256": _sha256(execution_payload),
            "slurm_handoff_sha256": _sha256((source / "slurm-handoff.json").read_bytes()),
        }
        _write_once(source / "timeout-evidence.json", _canonical(evidence))
        verified_source = _verify_source(source)
        result = _result(verified_source, _sha256(verifier_payload))
        _write_once(
            partial / "negative-cell-result.json",
            encode_negative_acceptance_results((result,)),
        )
        _write_once(partial / "verifier.py", verifier_payload)
        _write_once(
            partial / "package-provenance.json",
            _canonical(
                {
                    "schema_version": PRODUCTION_NEGATIVE_TIMEOUT_PROVENANCE_SCHEMA_V01,
                    "run_id": verified_source.run_id,
                    "source_tree_sha256": _sha256(_manifest(_tree_files(source))),
                    "verifier_sha256": _sha256(verifier_payload),
                }
            ),
        )
        _write_once(partial / "SHA256SUMS", _manifest(_tree_files(partial)))
        verified = verify_production_negative_timeout_package(
            partial, verifier_path=verifier_path
        )
        os.rename(partial, output)
        return ProductionNegativeTimeoutPackage(output, verified.result, VerifiedProductionNegativeTimeout(
            output / "source",
            verified.source.run_id,
            verified.source.job_id,
            verified.source.step_id,
            verified.source.workload_timeout_seconds,
            verified.source.evidence_sha256,
            verified.source.channel_event_counts,
        ))
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
