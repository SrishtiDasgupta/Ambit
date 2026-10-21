"""Atomic, source-bound N07 collector-terminal-failure package."""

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
from .network_channel_runtime import (
    NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
)
from .process_channel_capture_run import verify_process_channel_capture
from .production_apptainer_capture_run import verify_production_apptainer_capture
from .production_negative_collector_failure_linux import (
    PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01,
)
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


PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-collector-failure-evidence/v0.1"
)
PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-collector-failure-package-provenance/v0.1"
)
_DIGEST = re.compile(r"^[0-9a-f]{64}$")
_SOURCE_NAMES = {
    "apptainer",
    "collector-failure-evidence.json",
    "filesystem",
    "fault-injection.json",
    "network-failure",
    "process-lifecycle",
    "slurm-handoff.json",
    "workload-execution.json",
    "workload-ready.json",
    "workload-release.json",
}
_ROOT_NAMES = {
    "SHA256SUMS",
    "negative-cell-result.json",
    "package-provenance.json",
    "source",
    "verifier.py",
}
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024


class ProductionNegativeCollectorFailurePackageError(ValueError):
    """Raised when evidence cannot prove the frozen N07 outcome."""


@dataclass(frozen=True)
class VerifiedProductionNegativeCollectorFailure:
    directory: Path
    run_id: str
    job_id: int
    step_id: str
    failed_role: str
    collector_pid: int
    evidence_sha256: str
    recoverable_event_counts: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class ProductionNegativeCollectorFailurePackage:
    directory: Path
    result: NegativeAcceptanceCellResult
    source: VerifiedProductionNegativeCollectorFailure


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(value: object) -> bytes:
    return (
        json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        + "\n"
    ).encode("utf-8")


def _regular(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    descriptor = -1
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > _MAX_FILE_BYTES or (before.st_size == 0 and not allow_empty):
            raise OSError("unsafe")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeCollectorFailurePackageError(f"{field} is unavailable or unsafe") from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns, item.st_mode)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeCollectorFailurePackageError(f"{field} changed while read")
    return payload


def _tree_files(root: Path) -> dict[str, bytes]:
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionNegativeCollectorFailurePackageError("package is unavailable") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeCollectorFailurePackageError("package is unsafe")
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        relative = path.relative_to(root).as_posix()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeCollectorFailurePackageError("package contains a symlink")
        if stat.S_ISREG(metadata.st_mode):
            files[relative] = _regular(path, relative, allow_empty=True)
        elif not stat.S_ISDIR(metadata.st_mode):
            raise ProductionNegativeCollectorFailurePackageError("package contains an unsafe entry")
    return files


def _manifest(files: dict[str, bytes]) -> bytes:
    return "".join(f"{_sha256(files[name])}  {name}\n" for name in sorted(files)).encode("ascii")


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _document(path: Path, field: str) -> dict[str, object]:
    payload = _regular(path, field)
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeCollectorFailurePackageError(f"{field} is invalid") from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionNegativeCollectorFailurePackageError(f"{field} is noncanonical")
    return value


def _loaded_verifier(path: Path) -> bytes:
    payload = _regular(path, "N07 verifier")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_collector_failure_package",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeCollectorFailurePackageError(
            "N07 verifier disagrees with loaded implementation"
        ) from exc


def _verify_failure_tree(root: Path, run_id: str) -> tuple[str, int]:
    files = _tree_files(root)
    failure = _document(root / "runtime-failure.json", "network runtime failure")
    manifest = _document(root / "runtime-failure-manifest.json", "network failure manifest")
    if (
        failure != {
            "schema_version": NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
            "run_id": run_id,
            "failure_code": "collector-exit-invalid",
            "failed_role": "socket-lifecycle-transfer",
            "detail": "collector exit status -9",
        }
        or manifest.get("schema_version") != NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01
        or manifest.get("run_id") != run_id
        or not isinstance(manifest.get("files"), list)
    ):
        raise ProductionNegativeCollectorFailurePackageError("N07 collector diagnostic disagrees")
    bindings = manifest["files"]
    expected: dict[str, tuple[str, int]] = {}
    for item in bindings:
        if not isinstance(item, dict) or set(item) != {"name", "sha256", "size_bytes"}:
            raise ProductionNegativeCollectorFailurePackageError("N07 failure manifest is invalid")
        name, digest, size = item["name"], item["sha256"], item["size_bytes"]
        if not isinstance(name, str) or "/" in name or name in expected or not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None or isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ProductionNegativeCollectorFailurePackageError("N07 failure manifest is invalid")
        expected[name] = (digest, size)
    observed = {name: payload for name, payload in files.items() if name != "runtime-failure-manifest.json"}
    if set(expected) != set(observed):
        raise ProductionNegativeCollectorFailurePackageError("N07 failure manifest coverage disagrees")
    if any(_sha256(observed[name]) != digest or len(observed[name]) != size for name, (digest, size) in expected.items()):
        raise ProductionNegativeCollectorFailurePackageError("N07 failure bytes disagree")
    injection = _document(root.parent / "fault-injection.json", "N07 injection")
    if (
        injection.get("schema_version") != PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01
        or injection.get("run_id") != run_id
        or injection.get("channel") != "network-service"
        or injection.get("collector_role") != failure["failed_role"]
        or injection.get("signal") != 9
        or isinstance(injection.get("collector_pid"), bool)
        or not isinstance(injection.get("collector_pid"), int)
        or injection["collector_pid"] < 1
        or isinstance(injection.get("collector_process_start_ticks"), bool)
        or not isinstance(injection.get("collector_process_start_ticks"), int)
        or injection["collector_process_start_ticks"] < 1
    ):
        raise ProductionNegativeCollectorFailurePackageError("N07 injection evidence disagrees")
    return str(failure["failed_role"]), int(injection["collector_pid"])


def _verify_source(source: Path) -> VerifiedProductionNegativeCollectorFailure:
    try:
        names = {item.name for item in source.iterdir()}
    except OSError as exc:
        raise ProductionNegativeCollectorFailurePackageError("N07 source is unavailable") from exc
    if source.is_symlink() or not source.is_dir() or names != _SOURCE_NAMES:
        raise ProductionNegativeCollectorFailurePackageError("N07 source root disagrees")
    ready_payload = _regular(source / "workload-ready.json", "workload ready")
    release_payload = _regular(source / "workload-release.json", "workload release")
    execution_payload = _regular(source / "workload-execution.json", "workload execution")
    handoff_payload = _regular(source / "slurm-handoff.json", "Slurm handoff")
    try:
        ready = decode_production_workload_ready(ready_payload)
        release = decode_production_workload_release(release_payload)
        execution = decode_production_workload_execution_observation(execution_payload)
        handoff = decode_production_slurm_terminal_handoff(handoff_payload)
        validate_production_workload_release(ready, release)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeCollectorFailurePackageError("N07 release chain is invalid") from exc
    release_sha256 = _sha256(encode_production_workload_release(release))
    if (
        execution.run_id != release.run_id
        or execution.workload_release_sha256 != release_sha256
        or execution.termination is not ProductionWorkloadTermination.EXITED
        or execution.exit_code != 0
        or handoff.run_id != release.run_id
        or handoff.job_id != ready.subject.job_id
        or handoff.step_id != ready.subject.step_id
        or handoff.workload_release_sha256 != release_sha256
        or handoff.workload_execution_sha256 != _sha256(execution_payload)
    ):
        raise ProductionNegativeCollectorFailurePackageError("N07 terminal chain disagrees")
    process = verify_process_channel_capture(source / "process-lifecycle")
    filesystem = verify_filesystem_channel_capture(source / "filesystem")
    apptainer = verify_production_apptainer_capture(source / "apptainer")
    if (
        any(item.run_id != release.run_id or item.disposition is not SensorTerminalDisposition.COLLECTED or item.lost_record_count != 0 for item in (process, filesystem))
        or apptainer.run_id != release.run_id
        or apptainer.workload_termination is not ProductionWorkloadTermination.EXITED
        or apptainer.outcome.disposition is not SensorTerminalDisposition.COLLECTED
    ):
        raise ProductionNegativeCollectorFailurePackageError("N07 recoverable finalizers disagree")
    failed_role, collector_pid = _verify_failure_tree(source / "network-failure", release.run_id)
    evidence_payload = _regular(source / "collector-failure-evidence.json", "N07 evidence")
    evidence = _document(source / "collector-failure-evidence.json", "N07 evidence")
    expected = {
        "schema_version": PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_EVIDENCE_SCHEMA_V01,
        "run_id": release.run_id,
        "job_id": ready.subject.job_id,
        "step_id": ready.subject.step_id,
        "failed_channel": "network-service",
        "failed_collector_role": failed_role,
        "collector_pid": collector_pid,
        "injected_signal": 9,
        "terminal_failure_codes": ["network-collector-finalization-failed"],
        "trace_qualified": False,
        "recoverable_finalizers": ["filesystem", "process-lifecycle", "apptainer", "slurm-handoff"],
        "workload_ready_sha256": _sha256(ready_payload),
        "workload_release_sha256": release_sha256,
        "workload_execution_sha256": _sha256(execution_payload),
        "slurm_handoff_sha256": _sha256(handoff_payload),
        "fault_injection_sha256": _sha256(_regular(source / "fault-injection.json", "N07 injection")),
        "network_failure_manifest_sha256": _sha256(_regular(source / "network-failure" / "runtime-failure-manifest.json", "N07 failure manifest")),
    }
    if evidence != expected:
        raise ProductionNegativeCollectorFailurePackageError("N07 evidence disagrees")
    return VerifiedProductionNegativeCollectorFailure(
        source,
        release.run_id,
        ready.subject.job_id,
        ready.subject.step_id,
        failed_role,
        collector_pid,
        _sha256(evidence_payload),
        (("process-lifecycle", process.event_count), ("filesystem", filesystem.event_count)),
    )


def _result(source: VerifiedProductionNegativeCollectorFailure, verifier_sha256: str) -> NegativeAcceptanceCellResult:
    return NegativeAcceptanceCellResult(
        cell=NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE,
        source=NegativeAcceptanceSource.NATIVE_PLATFORM,
        observed_outcome=NegativeAcceptanceOutcome.TRACE_UNQUALIFIED_INDEPENDENT_FINALIZATION,
        evidence_schema_version=PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_EVIDENCE_SCHEMA_V01,
        evidence_sha256=source.evidence_sha256,
        verifier_sha256=verifier_sha256,
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )


def verify_production_negative_collector_failure_package(directory: Path, *, verifier_path: Path) -> ProductionNegativeCollectorFailurePackage:
    root = Path(directory)
    files = _tree_files(root)
    if {item.name for item in root.iterdir()} != _ROOT_NAMES:
        raise ProductionNegativeCollectorFailurePackageError("N07 package root disagrees")
    manifest = files.pop("SHA256SUMS", None)
    if manifest is None or manifest != _manifest(files):
        raise ProductionNegativeCollectorFailurePackageError("N07 package manifest disagrees")
    verifier_payload = _loaded_verifier(verifier_path)
    if files.get("verifier.py") != verifier_payload:
        raise ProductionNegativeCollectorFailurePackageError("N07 verifier copy disagrees")
    source = _verify_source(root / "source")
    try:
        decoded = decode_negative_acceptance_results(files.get("negative-cell-result.json", b""))
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeCollectorFailurePackageError("N07 result is invalid") from exc
    result = _result(source, _sha256(verifier_payload))
    if decoded != (result,):
        raise ProductionNegativeCollectorFailurePackageError("N07 result disagrees")
    provenance = _document(root / "package-provenance.json", "N07 provenance")
    if provenance != {
        "schema_version": PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_PROVENANCE_SCHEMA_V01,
        "run_id": source.run_id,
        "source_tree_sha256": _sha256(_manifest(_tree_files(root / "source"))),
        "verifier_sha256": _sha256(verifier_payload),
    }:
        raise ProductionNegativeCollectorFailurePackageError("N07 provenance disagrees")
    return ProductionNegativeCollectorFailurePackage(root, result, source)


def materialize_production_negative_collector_failure_package(*, coordination_root: Path, verifier_path: Path, destination: Path) -> ProductionNegativeCollectorFailurePackage:
    root, output = Path(coordination_root), Path(destination)
    partial = output.with_name(output.name + ".partial")
    if output.exists() or output.is_symlink() or partial.exists() or partial.is_symlink():
        raise FileExistsError(output)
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
            "fault-injection.json": root / "negative-collector-terminal-failure.json",
        }
        for name, path in files.items():
            _write_once(source / name, _regular(path, name))
        for source_path, name in (
            (root / "terminal" / "process-lifecycle", "process-lifecycle"),
            (root / "terminal" / "filesystem", "filesystem"),
            (root / "terminal" / "apptainer", "apptainer"),
            (root / "runtime" / "network-service", "network-failure"),
        ):
            _tree_files(source_path)
            shutil.copytree(source_path, source / name, symlinks=False)
        ready = decode_production_workload_ready((source / "workload-ready.json").read_bytes())
        release = decode_production_workload_release((source / "workload-release.json").read_bytes())
        injection = _document(source / "fault-injection.json", "N07 injection")
        evidence = {
            "schema_version": PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_EVIDENCE_SCHEMA_V01,
            "run_id": release.run_id,
            "job_id": ready.subject.job_id,
            "step_id": ready.subject.step_id,
            "failed_channel": "network-service",
            "failed_collector_role": "socket-lifecycle-transfer",
            "collector_pid": injection["collector_pid"],
            "injected_signal": 9,
            "terminal_failure_codes": ["network-collector-finalization-failed"],
            "trace_qualified": False,
            "recoverable_finalizers": ["filesystem", "process-lifecycle", "apptainer", "slurm-handoff"],
            "workload_ready_sha256": _sha256((source / "workload-ready.json").read_bytes()),
            "workload_release_sha256": _sha256(encode_production_workload_release(release)),
            "workload_execution_sha256": _sha256((source / "workload-execution.json").read_bytes()),
            "slurm_handoff_sha256": _sha256((source / "slurm-handoff.json").read_bytes()),
            "fault_injection_sha256": _sha256((source / "fault-injection.json").read_bytes()),
            "network_failure_manifest_sha256": _sha256((source / "network-failure" / "runtime-failure-manifest.json").read_bytes()),
        }
        _write_once(source / "collector-failure-evidence.json", _canonical(evidence))
        verified_source = _verify_source(source)
        result = _result(verified_source, _sha256(verifier_payload))
        _write_once(partial / "negative-cell-result.json", encode_negative_acceptance_results((result,)))
        _write_once(partial / "verifier.py", verifier_payload)
        _write_once(partial / "package-provenance.json", _canonical({
            "schema_version": PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_PROVENANCE_SCHEMA_V01,
            "run_id": verified_source.run_id,
            "source_tree_sha256": _sha256(_manifest(_tree_files(source))),
            "verifier_sha256": _sha256(verifier_payload),
        }))
        _write_once(partial / "SHA256SUMS", _manifest(_tree_files(partial)))
        verified = verify_production_negative_collector_failure_package(partial, verifier_path=verifier_path)
        os.rename(partial, output)
        return ProductionNegativeCollectorFailurePackage(
            output,
            verified.result,
            VerifiedProductionNegativeCollectorFailure(
                output / "source",
                verified.source.run_id,
                verified.source.job_id,
                verified.source.step_id,
                verified.source.failed_role,
                verified.source.collector_pid,
                verified.source.evidence_sha256,
                verified.source.recoverable_event_counts,
            ),
        )
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
