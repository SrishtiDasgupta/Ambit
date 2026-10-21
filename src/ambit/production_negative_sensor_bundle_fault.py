"""Atomic production-bound N09/N10 seven-channel package qualification."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from . import production_sensor_bundle_package as sensor_bundle_module
from .production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PACKAGE_PROVENANCE_SCHEMA_V01,
    ProductionSensorBundlePackageError,
)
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
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_results,
    encode_negative_acceptance_results,
)


PRODUCTION_NEGATIVE_SENSOR_BUNDLE_FAULT_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-sensor-bundle-fault-evidence/v0.1"
)
PRODUCTION_NEGATIVE_SENSOR_BUNDLE_FAULT_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-sensor-bundle-fault-provenance/v0.1"
)
_TARGET = "production-seven-channel-sensor-bundle"
_CELLS = frozenset(
    {
        NegativeAcceptanceCell.MISSING_EVIDENCE,
        NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
    }
)
_MISSING_PATH = "controls/workload-release.json"
_SUBSTITUTED_PATH = "channels/process-lifecycle/process.jsonl"
_ROOT_NAMES = {
    "SHA256SUMS",
    "baseline-package",
    "faulted-package",
    "negative-cell-evidence.json",
    "negative-cell-provenance.json",
    "negative-cell-result.json",
    "target-verifier.py",
    "verifier.py",
}
_MAXIMUM_FILE_BYTES = 2 * 1024 * 1024 * 1024


class ProductionNegativeSensorBundleFaultError(ValueError):
    """Raised when a production-bound N09/N10 receipt is not exact."""


@dataclass(frozen=True)
class ProductionNegativeSensorBundleFaultVerification:
    result: NegativeAcceptanceCellResult
    evidence_payload: bytes


@dataclass(frozen=True)
class ProductionNegativeSensorBundleFault:
    directory: Path
    verification: ProductionNegativeSensorBundleFaultVerification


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
            or before.st_size > _MAXIMUM_FILE_BYTES
            or (before.st_size == 0 and not allow_empty)
        ):
            raise OSError("unsafe")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeSensorBundleFaultError(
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
    )
    payload = b"".join(chunks)
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeSensorBundleFaultError(
            f"{field} changed while read"
        )
    return payload


def _real_directory(path: Path, field: str) -> Path:
    value = Path(path)
    try:
        metadata = value.lstat()
    except OSError as exc:
        raise ProductionNegativeSensorBundleFaultError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeSensorBundleFaultError(f"{field} is unsafe")
    return value


def _tree(root: Path, field: str) -> tuple[tuple[str, ...], dict[str, bytes]]:
    source = _real_directory(root, field)
    directories: list[str] = []
    payloads: dict[str, bytes] = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeSensorBundleFaultError(
                f"{field} contains a symlink"
            )
        if stat.S_ISDIR(metadata.st_mode):
            directories.append(relative)
        elif stat.S_ISREG(metadata.st_mode):
            payloads[relative] = _regular(
                path,
                f"{field} {relative}",
                allow_empty=True,
            )
        else:
            raise ProductionNegativeSensorBundleFaultError(
                f"{field} contains an unsafe entry"
            )
    return tuple(directories), payloads


def _tree_manifest(payloads: dict[str, bytes]) -> bytes:
    return _canonical(
        [
            {
                "path": name,
                "sha256": _sha256(payloads[name]),
                "size_bytes": len(payloads[name]),
            }
            for name in sorted(payloads)
        ]
    )


def _receipt_manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _sensor_bundle_manifest(root: Path) -> bytes:
    try:
        return sensor_bundle_module.compute_production_sensor_bundle_manifest(
            root
        )
    except ProductionSensorBundlePackageError as exc:
        raise ProductionNegativeSensorBundleFaultError(
            "faulted sensor-bundle manifest cannot be computed"
        ) from exc


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
        0o400,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _replace(path: Path, payload: bytes, field: str) -> None:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise ProductionNegativeSensorBundleFaultError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise ProductionNegativeSensorBundleFaultError(f"{field} is unsafe")
    path.chmod(0o600)
    try:
        path.write_bytes(payload)
    finally:
        path.chmod(0o400)


def _copy_tree(
    *,
    destination: Path,
    directories: tuple[str, ...],
    payloads: dict[str, bytes],
) -> None:
    destination.mkdir(mode=0o700)
    for relative in sorted(directories, key=lambda item: (item.count("/"), item)):
        (destination / relative).mkdir(mode=0o700)
    for relative, payload in payloads.items():
        _write_once(destination / relative, payload)


def _bound_source(*, module_name: str, path: Path, field: str) -> bytes:
    payload = _regular(Path(path), field)
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeSensorBundleFaultError(
            f"{field} disagrees with loaded implementation"
        ) from exc


def _implementations(
    *, target_verifier_path: Path, verifier_path: Path
) -> tuple[bytes, bytes]:
    return (
        _bound_source(
            module_name="src.ambit.production_sensor_bundle_package",
            path=target_verifier_path,
            field="target sensor-bundle verifier",
        ),
        _bound_source(
            module_name="src.ambit.production_negative_sensor_bundle_fault",
            path=verifier_path,
            field="sensor-bundle fault verifier",
        ),
    )


def _verified_baseline(*, directory: Path):
    try:
        package = sensor_bundle_module.verify_production_sensor_bundle_package(
            directory
        )
    except (OSError, TypeError, ValueError, ProductionSensorBundlePackageError) as exc:
        raise ProductionNegativeSensorBundleFaultError(
            "baseline sensor bundle replay failed"
        ) from exc
    if package.terminal.qualification.qualified is not True:
        raise ProductionNegativeSensorBundleFaultError(
            "baseline sensor bundle is not qualified"
        )
    return package


def _inject(cell: NegativeAcceptanceCell, root: Path) -> str:
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        target = root / _MISSING_PATH
        _regular(target, "missing-evidence target")
        target.unlink()
    elif cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        target = root / _SUBSTITUTED_PATH
        payload = _regular(target, "substitution target", allow_empty=True)
        _replace(target, payload + b"substituted\n", "substitution target")
    else:
        raise ProductionNegativeSensorBundleFaultError(
            "cell is not N09 or N10"
        )
    _replace(
        root / "SHA256SUMS",
        _sensor_bundle_manifest(root),
        "faulted sensor-bundle manifest",
    )
    return (
        "missing-required-bundle-control"
        if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
        else "process-channel-semantic-replay-rejected"
    )


def _require_rejected(
    *, cell: NegativeAcceptanceCell, directory: Path
) -> str:
    expected_path = (
        _MISSING_PATH
        if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
        else _SUBSTITUTED_PATH
    )
    target = directory / expected_path
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        if target.exists() or target.is_symlink():
            raise ProductionNegativeSensorBundleFaultError(
                "required bundle control was not removed"
            )
        expected_error = "production bundle control is invalid"
        reason_code = "missing-required-bundle-control"
    elif cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        if not target.is_file() or target.is_symlink():
            raise ProductionNegativeSensorBundleFaultError(
                "substituted process stream is unavailable"
            )
        expected_error = "process-lifecycle semantic replay failed"
        reason_code = "process-channel-semantic-replay-rejected"
    else:
        raise ProductionNegativeSensorBundleFaultError(
            "cell is not N09 or N10"
        )
    observed_manifest = _regular(
        directory / "SHA256SUMS", "faulted sensor-bundle manifest"
    )
    if observed_manifest != _sensor_bundle_manifest(directory):
        raise ProductionNegativeSensorBundleFaultError(
            "faulted sensor-bundle outer manifest is inconsistent"
        )
    try:
        sensor_bundle_module.verify_production_sensor_bundle_package(directory)
    except ProductionSensorBundlePackageError as exc:
        if str(exc) != expected_error:
            raise ProductionNegativeSensorBundleFaultError(
                "sensor bundle failed at an unexpected boundary: "
                f"{exc}"
            ) from exc
        return reason_code
    raise ProductionNegativeSensorBundleFaultError(
        "faulted sensor bundle unexpectedly replayed"
    )


def _outcome(cell: NegativeAcceptanceCell) -> NegativeAcceptanceOutcome:
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        return NegativeAcceptanceOutcome.BLOCKED_MISSING_EVIDENCE
    if cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        return NegativeAcceptanceOutcome.SEMANTIC_REPLAY_REJECTED_SUBSTITUTION
    raise ProductionNegativeSensorBundleFaultError("cell is not N09 or N10")


def _verification(
    *,
    cell: NegativeAcceptanceCell,
    run_id: str,
    baseline_payloads: dict[str, bytes],
    faulted_payloads: dict[str, bytes],
    reason_code: str,
    target_verifier: bytes,
    verifier: bytes,
) -> ProductionNegativeSensorBundleFaultVerification:
    evidence = _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_SENSOR_BUNDLE_FAULT_EVIDENCE_SCHEMA_V01
            ),
            "cell": cell.value,
            "target": _TARGET,
            "target_schema": (
                PRODUCTION_SENSOR_BUNDLE_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "run_id": run_id,
            "fault_kind": (
                "required-control-removed-and-outer-manifest-resealed"
                if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
                else "process-stream-substituted-and-outer-manifest-resealed"
            ),
            "injected_path": (
                _MISSING_PATH
                if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
                else _SUBSTITUTED_PATH
            ),
            "baseline_manifest_sha256": _sha256(
                baseline_payloads["SHA256SUMS"]
            ),
            "faulted_manifest_sha256": _sha256(
                faulted_payloads["SHA256SUMS"]
            ),
            "baseline_tree_manifest_sha256": _sha256(
                _tree_manifest(baseline_payloads)
            ),
            "faulted_tree_manifest_sha256": _sha256(
                _tree_manifest(faulted_payloads)
            ),
            "outer_manifest_consistent": True,
            "replay_rejection": "production-sensor-bundle-replay-rejected",
            "rejection_reason_code": reason_code,
            "target_verifier_sha256": _sha256(target_verifier),
        }
    )
    result = NegativeAcceptanceCellResult(
        cell=cell,
        source=NegativeAcceptanceSource.DISPOSABLE_COPY,
        observed_outcome=_outcome(cell),
        evidence_schema_version=(
            PRODUCTION_NEGATIVE_SENSOR_BUNDLE_FAULT_EVIDENCE_SCHEMA_V01
        ),
        evidence_sha256=_sha256(evidence),
        verifier_sha256=_sha256(verifier),
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )
    return ProductionNegativeSensorBundleFaultVerification(result, evidence)


def _provenance(
    *,
    verification: ProductionNegativeSensorBundleFaultVerification,
    baseline_directories: tuple[str, ...],
    baseline_payloads: dict[str, bytes],
    faulted_directories: tuple[str, ...],
    faulted_payloads: dict[str, bytes],
    target_verifier: bytes,
    verifier: bytes,
    result_payload: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_SENSOR_BUNDLE_FAULT_PROVENANCE_SCHEMA_V01
            ),
            "cell": verification.result.cell.value,
            "source": verification.result.source.value,
            "target": _TARGET,
            "baseline_directories": list(baseline_directories),
            "baseline_tree_manifest_sha256": _sha256(
                _tree_manifest(baseline_payloads)
            ),
            "faulted_directories": list(faulted_directories),
            "faulted_tree_manifest_sha256": _sha256(
                _tree_manifest(faulted_payloads)
            ),
            "target_verifier_sha256": _sha256(target_verifier),
            "verifier_sha256": _sha256(verifier),
            "evidence_sha256": _sha256(verification.evidence_payload),
            "result_sha256": _sha256(result_payload),
        }
    )


def materialize_production_negative_sensor_bundle_fault(
    *,
    cell: NegativeAcceptanceCell,
    baseline_package: Path,
    target_verifier_path: Path,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativeSensorBundleFault:
    """Copy, fault, reject, seal, and replay one production bundle cell."""

    if cell not in _CELLS:
        raise ProductionNegativeSensorBundleFaultError(
            "cell is not N09 or N10"
        )
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativeSensorBundleFaultError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativeSensorBundleFaultError(
            "destination parent must be a real directory"
        )
    baseline = _real_directory(
        Path(baseline_package), "baseline production sensor bundle"
    )
    target_verifier, verifier = _implementations(
        target_verifier_path=target_verifier_path,
        verifier_path=verifier_path,
    )
    baseline_result = _verified_baseline(directory=baseline)
    baseline_directories, baseline_payloads = _tree(
        baseline, "baseline production sensor bundle"
    )
    try:
        partial.mkdir(mode=0o700)
        copied_baseline = partial / "baseline-package"
        faulted = partial / "faulted-package"
        _copy_tree(
            destination=copied_baseline,
            directories=baseline_directories,
            payloads=baseline_payloads,
        )
        _copy_tree(
            destination=faulted,
            directories=baseline_directories,
            payloads=baseline_payloads,
        )
        copied_result = _verified_baseline(directory=copied_baseline)
        if copied_result.run_id != baseline_result.run_id:
            raise ProductionNegativeSensorBundleFaultError(
                "copied baseline run identity disagrees"
            )
        _inject(cell, faulted)
        reason_code = _require_rejected(cell=cell, directory=faulted)
        faulted_directories, faulted_payloads = _tree(
            faulted, "faulted production sensor bundle"
        )
        verification = _verification(
            cell=cell,
            run_id=baseline_result.run_id,
            baseline_payloads=baseline_payloads,
            faulted_payloads=faulted_payloads,
            reason_code=reason_code,
            target_verifier=target_verifier,
            verifier=verifier,
        )
        result_payload = encode_negative_acceptance_results(
            (verification.result,)
        )
        provenance = _provenance(
            verification=verification,
            baseline_directories=baseline_directories,
            baseline_payloads=baseline_payloads,
            faulted_directories=faulted_directories,
            faulted_payloads=faulted_payloads,
            target_verifier=target_verifier,
            verifier=verifier,
            result_payload=result_payload,
        )
        root_payloads = {
            "negative-cell-evidence.json": verification.evidence_payload,
            "negative-cell-provenance.json": provenance,
            "negative-cell-result.json": result_payload,
            "target-verifier.py": target_verifier,
            "verifier.py": verifier,
            **{
                f"baseline-package/{name}": payload
                for name, payload in baseline_payloads.items()
            },
            **{
                f"faulted-package/{name}": payload
                for name, payload in faulted_payloads.items()
            },
        }
        for name in (
            "negative-cell-evidence.json",
            "negative-cell-provenance.json",
            "negative-cell-result.json",
            "target-verifier.py",
            "verifier.py",
        ):
            _write_once(partial / name, root_payloads[name])
        _write_once(partial / "SHA256SUMS", _receipt_manifest(root_payloads))
        descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.rename(partial, output)
        descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except BaseException:
        # The unpublished tree is diagnostic evidence. A retry must use a
        # fresh destination rather than silently erasing the failed attempt.
        raise
    return ProductionNegativeSensorBundleFault(output, verification)


def verify_production_negative_sensor_bundle_fault(
    *,
    directory: Path,
    target_verifier_path: Path,
    verifier_path: Path,
) -> ProductionNegativeSensorBundleFault:
    """Re-hash and semantically replay one production-bound N09/N10 receipt."""

    root = _real_directory(
        Path(directory), "negative production sensor-bundle evidence"
    )
    if {item.name for item in root.iterdir()} != _ROOT_NAMES:
        raise ProductionNegativeSensorBundleFaultError(
            "negative sensor-bundle fault root set disagrees"
        )
    target_verifier, verifier = _implementations(
        target_verifier_path=target_verifier_path,
        verifier_path=verifier_path,
    )
    if (
        _regular(
            root / "target-verifier.py", "preserved target verifier"
        )
        != target_verifier
        or _regular(root / "verifier.py", "preserved fault verifier")
        != verifier
    ):
        raise ProductionNegativeSensorBundleFaultError(
            "preserved implementation disagrees"
        )
    result_payload = _regular(
        root / "negative-cell-result.json", "negative result"
    )
    try:
        results = decode_negative_acceptance_results(result_payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeSensorBundleFaultError(
            "negative result is invalid"
        ) from exc
    if len(results) != 1 or results[0].cell not in _CELLS:
        raise ProductionNegativeSensorBundleFaultError(
            "negative result must contain exactly one N09 or N10 result"
        )
    result = results[0]
    if result.source is not NegativeAcceptanceSource.DISPOSABLE_COPY:
        raise ProductionNegativeSensorBundleFaultError(
            "negative result source disagrees"
        )
    baseline = root / "baseline-package"
    faulted = root / "faulted-package"
    baseline_result = _verified_baseline(directory=baseline)
    reason_code = _require_rejected(cell=result.cell, directory=faulted)
    baseline_directories, baseline_payloads = _tree(
        baseline, "baseline production sensor bundle"
    )
    faulted_directories, faulted_payloads = _tree(
        faulted, "faulted production sensor bundle"
    )
    verification = _verification(
        cell=result.cell,
        run_id=baseline_result.run_id,
        baseline_payloads=baseline_payloads,
        faulted_payloads=faulted_payloads,
        reason_code=reason_code,
        target_verifier=target_verifier,
        verifier=verifier,
    )
    if verification.result != result:
        raise ProductionNegativeSensorBundleFaultError(
            "replayed negative result disagrees"
        )
    evidence = _regular(
        root / "negative-cell-evidence.json", "negative evidence"
    )
    if evidence != verification.evidence_payload:
        raise ProductionNegativeSensorBundleFaultError(
            "replayed negative evidence disagrees"
        )
    provenance = _regular(
        root / "negative-cell-provenance.json", "negative provenance"
    )
    expected_provenance = _provenance(
        verification=verification,
        baseline_directories=baseline_directories,
        baseline_payloads=baseline_payloads,
        faulted_directories=faulted_directories,
        faulted_payloads=faulted_payloads,
        target_verifier=target_verifier,
        verifier=verifier,
        result_payload=result_payload,
    )
    if provenance != expected_provenance:
        raise ProductionNegativeSensorBundleFaultError(
            "negative provenance disagrees"
        )
    payloads = {
        "negative-cell-evidence.json": evidence,
        "negative-cell-provenance.json": provenance,
        "negative-cell-result.json": result_payload,
        "target-verifier.py": target_verifier,
        "verifier.py": verifier,
        **{
            f"baseline-package/{name}": payload
            for name, payload in baseline_payloads.items()
        },
        **{
            f"faulted-package/{name}": payload
            for name, payload in faulted_payloads.items()
        },
    }
    if _regular(root / "SHA256SUMS", "package manifest") != (
        _receipt_manifest(payloads)
    ):
        raise ProductionNegativeSensorBundleFaultError(
            "negative sensor-bundle fault manifest disagrees"
        )
    return ProductionNegativeSensorBundleFault(root, verification)
