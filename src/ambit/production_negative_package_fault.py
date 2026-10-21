"""Atomic N09/N10 qualification against disposable source-bound packages."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_slurm_package import (
    ProductionNegativeSlurmPackageError,
    verify_production_negative_slurm_package,
)
from .production_negative_slurm_verifier import (
    ProductionNegativeSlurmVerification,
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


PRODUCTION_NEGATIVE_PACKAGE_FAULT_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-package-fault-evidence/v0.1"
)
PRODUCTION_NEGATIVE_PACKAGE_FAULT_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-package-fault-provenance/v0.1"
)
_CELLS = frozenset(
    {
        NegativeAcceptanceCell.MISSING_EVIDENCE,
        NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
    }
)
_BASELINE_CELL = NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
_MISSING_PATH = "negative-cell-evidence.json"
_SUBSTITUTED_PATH = "source/provenance.json"
_ROOT_FILES = {
    "SHA256SUMS",
    "baseline-package",
    "faulted-package",
    "negative-cell-evidence.json",
    "negative-cell-provenance.json",
    "negative-cell-result.json",
    "target-cell-verifier.py",
    "target-package-verifier.py",
    "verifier.py",
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativePackageFaultError(ValueError):
    """Raised when N09/N10 evidence does not prove fail-closed replay."""


@dataclass(frozen=True)
class ProductionNegativePackageFault:
    directory: Path
    verification: ProductionNegativeSlurmVerification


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
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativePackageFaultError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    payload = b"".join(chunks)
    identity = lambda item: (  # noqa: E731
        item.st_dev,
        item.st_ino,
        item.st_size,
        item.st_mtime_ns,
        item.st_ctime_ns,
    )
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativePackageFaultError(f"{field} changed while read")
    return payload


def _real_directory(path: Path, field: str) -> Path:
    value = Path(path)
    try:
        metadata = value.lstat()
    except OSError as exc:
        raise ProductionNegativePackageFaultError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativePackageFaultError(f"{field} is unsafe")
    return value


def _tree(root: Path, field: str) -> tuple[tuple[str, ...], dict[str, bytes]]:
    source = _real_directory(root, field)
    directories: list[str] = []
    payloads: dict[str, bytes] = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativePackageFaultError(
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
            raise ProductionNegativePackageFaultError(
                f"{field} contains an unsafe entry"
            )
    return tuple(directories), payloads


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _tree_manifest(payloads: dict[str, bytes]) -> bytes:
    return _manifest(payloads)


def _negative_package_manifest(root: Path) -> bytes:
    _, payloads = _tree(root, "faulted target package")
    payloads.pop("SHA256SUMS", None)
    return _manifest(payloads)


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


def _copy_tree(
    *,
    destination: Path,
    directories: tuple[str, ...],
    payloads: dict[str, bytes],
) -> None:
    destination.mkdir(mode=0o700)
    for relative in sorted(directories, key=lambda value: (value.count("/"), value)):
        (destination / relative).mkdir(mode=0o700)
    for relative, payload in payloads.items():
        _write_once(destination / relative, payload)


def _bound_source(
    *,
    module_name: str,
    path: Path,
    field: str,
) -> bytes:
    payload = _regular(Path(path), field)
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativePackageFaultError(
            f"{field} disagrees with loaded implementation"
        ) from exc


def _implementations(
    *,
    target_package_verifier_path: Path,
    target_cell_verifier_path: Path,
    verifier_path: Path,
) -> tuple[bytes, bytes, bytes]:
    return (
        _bound_source(
            module_name="src.ambit.production_negative_slurm_package",
            path=target_package_verifier_path,
            field="target package verifier",
        ),
        _bound_source(
            module_name="src.ambit.production_negative_slurm_verifier",
            path=target_cell_verifier_path,
            field="target cell verifier",
        ),
        _bound_source(
            module_name="src.ambit.production_negative_package_fault",
            path=verifier_path,
            field="package fault verifier",
        ),
    )


def _verified_baseline(
    *, directory: Path, target_cell_verifier_path: Path
):
    try:
        package = verify_production_negative_slurm_package(
            directory=directory,
            verifier_path=target_cell_verifier_path,
        )
    except (OSError, TypeError, ValueError, ProductionNegativeSlurmPackageError) as exc:
        raise ProductionNegativePackageFaultError(
            "baseline target package replay failed"
        ) from exc
    if package.verification.result.cell is not _BASELINE_CELL:
        raise ProductionNegativePackageFaultError(
            "baseline must be an N01 source-bound package"
        )
    return package


def _inject(cell: NegativeAcceptanceCell, root: Path) -> tuple[str, bool]:
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        target = root / _MISSING_PATH
        try:
            metadata = target.lstat()
        except OSError as exc:
            raise ProductionNegativePackageFaultError(
                "declared missing-evidence target is unavailable"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise ProductionNegativePackageFaultError(
                "declared missing-evidence target is unsafe"
            )
        target.unlink()
        return _MISSING_PATH, False
    if cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        target = root / _SUBSTITUTED_PATH
        payload = _regular(target, "declared substitution target")
        target.chmod(0o600)
        try:
            target.write_bytes(payload + b"substituted\n")
        finally:
            target.chmod(0o400)
        manifest = root / "SHA256SUMS"
        manifest.chmod(0o600)
        try:
            manifest.write_bytes(_negative_package_manifest(root))
        finally:
            manifest.chmod(0o400)
        return _SUBSTITUTED_PATH, True
    raise ProductionNegativePackageFaultError("cell is not N09 or N10")


def _require_rejected(
    *,
    cell: NegativeAcceptanceCell,
    directory: Path,
    target_cell_verifier_path: Path,
) -> str:
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        if (directory / _MISSING_PATH).exists() or (
            directory / _MISSING_PATH
        ).is_symlink():
            raise ProductionNegativePackageFaultError(
                "required member was not removed"
            )
    elif cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        observed = _regular(directory / "SHA256SUMS", "faulted outer manifest")
        if observed != _negative_package_manifest(directory):
            raise ProductionNegativePackageFaultError(
                "substituted package outer manifest is inconsistent"
            )
    else:
        raise ProductionNegativePackageFaultError("cell is not N09 or N10")
    try:
        verify_production_negative_slurm_package(
            directory=directory,
            verifier_path=target_cell_verifier_path,
        )
    except ProductionNegativeSlurmPackageError as exc:
        observed = str(exc)
        expected = (
            "negative Slurm package root file set is invalid"
            if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
            else "negative Slurm cell verification failed"
        )
        if observed != expected:
            raise ProductionNegativePackageFaultError(
                "target package failed at an unexpected boundary"
            ) from exc
        return (
            "missing-required-package-member"
            if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
            else "nested-semantic-source-disagreement"
        )
    raise ProductionNegativePackageFaultError(
        "faulted target package unexpectedly replayed"
    )


def _outcome(cell: NegativeAcceptanceCell) -> NegativeAcceptanceOutcome:
    if cell is NegativeAcceptanceCell.MISSING_EVIDENCE:
        return NegativeAcceptanceOutcome.BLOCKED_MISSING_EVIDENCE
    if cell is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION:
        return NegativeAcceptanceOutcome.SEMANTIC_REPLAY_REJECTED_SUBSTITUTION
    raise ProductionNegativePackageFaultError("cell is not N09 or N10")


def _verification(
    *,
    cell: NegativeAcceptanceCell,
    baseline_payloads: dict[str, bytes],
    faulted_payloads: dict[str, bytes],
    injected_path: str,
    outer_manifest_consistent: bool,
    rejection_reason_code: str,
    target_package_verifier: bytes,
    target_cell_verifier: bytes,
    verifier: bytes,
) -> ProductionNegativeSlurmVerification:
    baseline_manifest = baseline_payloads.get("SHA256SUMS")
    faulted_manifest = faulted_payloads.get("SHA256SUMS")
    if baseline_manifest is None or faulted_manifest is None:
        raise ProductionNegativePackageFaultError(
            "target package manifest is unavailable"
        )
    evidence = _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_PACKAGE_FAULT_EVIDENCE_SCHEMA_V01
            ),
            "cell": cell.value,
            "baseline_cell": _BASELINE_CELL.value,
            "fault_kind": (
                "required-member-removed"
                if cell is NegativeAcceptanceCell.MISSING_EVIDENCE
                else "nested-source-substituted-and-outer-manifest-resealed"
            ),
            "injected_path": injected_path,
            "baseline_manifest_sha256": _sha256(baseline_manifest),
            "faulted_manifest_sha256": _sha256(faulted_manifest),
            "baseline_tree_manifest_sha256": _sha256(
                _tree_manifest(baseline_payloads)
            ),
            "faulted_tree_manifest_sha256": _sha256(
                _tree_manifest(faulted_payloads)
            ),
            "outer_manifest_consistent": outer_manifest_consistent,
            "replay_rejection": "target-package-replay-rejected",
            "rejection_reason_code": rejection_reason_code,
            "target_package_verifier_sha256": _sha256(
                target_package_verifier
            ),
            "target_cell_verifier_sha256": _sha256(target_cell_verifier),
        }
    )
    result = NegativeAcceptanceCellResult(
        cell=cell,
        source=NegativeAcceptanceSource.DISPOSABLE_COPY,
        observed_outcome=_outcome(cell),
        evidence_schema_version=(
            PRODUCTION_NEGATIVE_PACKAGE_FAULT_EVIDENCE_SCHEMA_V01
        ),
        evidence_sha256=_sha256(evidence),
        verifier_sha256=_sha256(verifier),
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )
    return ProductionNegativeSlurmVerification(result, evidence)


def _provenance(
    *,
    verification: ProductionNegativeSlurmVerification,
    baseline_directories: tuple[str, ...],
    baseline_payloads: dict[str, bytes],
    faulted_directories: tuple[str, ...],
    faulted_payloads: dict[str, bytes],
    target_package_verifier: bytes,
    target_cell_verifier: bytes,
    verifier: bytes,
    result_payload: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_PACKAGE_FAULT_PROVENANCE_SCHEMA_V01
            ),
            "cell": verification.result.cell.value,
            "source": verification.result.source.value,
            "baseline_directories": list(baseline_directories),
            "baseline_tree_manifest_sha256": _sha256(
                _tree_manifest(baseline_payloads)
            ),
            "faulted_directories": list(faulted_directories),
            "faulted_tree_manifest_sha256": _sha256(
                _tree_manifest(faulted_payloads)
            ),
            "target_package_verifier_sha256": _sha256(
                target_package_verifier
            ),
            "target_cell_verifier_sha256": _sha256(target_cell_verifier),
            "verifier_sha256": _sha256(verifier),
            "evidence_sha256": _sha256(verification.evidence_payload),
            "result_sha256": _sha256(result_payload),
        }
    )


def materialize_production_negative_package_fault(
    *,
    cell: NegativeAcceptanceCell,
    baseline_package: Path,
    target_package_verifier_path: Path,
    target_cell_verifier_path: Path,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativePackageFault:
    """Create one immutable N09/N10 receipt from a disposable package copy."""

    if cell not in _CELLS:
        raise ProductionNegativePackageFaultError("cell is not N09 or N10")
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativePackageFaultError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativePackageFaultError(
            "destination parent must be a real directory"
        )
    baseline = _real_directory(Path(baseline_package), "baseline target package")
    (
        target_package_verifier,
        target_cell_verifier,
        verifier,
    ) = _implementations(
        target_package_verifier_path=target_package_verifier_path,
        target_cell_verifier_path=target_cell_verifier_path,
        verifier_path=verifier_path,
    )
    _verified_baseline(
        directory=baseline,
        target_cell_verifier_path=target_cell_verifier_path,
    )
    baseline_directories, baseline_payloads = _tree(
        baseline, "baseline target package"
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
        _verified_baseline(
            directory=copied_baseline,
            target_cell_verifier_path=target_cell_verifier_path,
        )
        injected_path, outer_manifest_consistent = _inject(cell, faulted)
        rejection_reason_code = _require_rejected(
            cell=cell,
            directory=faulted,
            target_cell_verifier_path=target_cell_verifier_path,
        )
        faulted_directories, faulted_payloads = _tree(
            faulted, "faulted target package"
        )
        verification = _verification(
            cell=cell,
            baseline_payloads=baseline_payloads,
            faulted_payloads=faulted_payloads,
            injected_path=injected_path,
            outer_manifest_consistent=outer_manifest_consistent,
            rejection_reason_code=rejection_reason_code,
            target_package_verifier=target_package_verifier,
            target_cell_verifier=target_cell_verifier,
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
            target_package_verifier=target_package_verifier,
            target_cell_verifier=target_cell_verifier,
            verifier=verifier,
            result_payload=result_payload,
        )
        root_payloads = {
            "negative-cell-evidence.json": verification.evidence_payload,
            "negative-cell-provenance.json": provenance,
            "negative-cell-result.json": result_payload,
            "target-cell-verifier.py": target_cell_verifier,
            "target-package-verifier.py": target_package_verifier,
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
            "target-cell-verifier.py",
            "target-package-verifier.py",
            "verifier.py",
        ):
            _write_once(partial / name, root_payloads[name])
        _write_once(partial / "SHA256SUMS", _manifest(root_payloads))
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
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionNegativePackageFault(output, verification)


def verify_production_negative_package_fault(
    *,
    directory: Path,
    target_package_verifier_path: Path,
    target_cell_verifier_path: Path,
    verifier_path: Path,
) -> ProductionNegativePackageFault:
    """Re-hash and semantically replay one immutable N09/N10 receipt."""

    root = _real_directory(Path(directory), "negative package-fault evidence")
    if {item.name for item in root.iterdir()} != _ROOT_FILES:
        raise ProductionNegativePackageFaultError(
            "negative package-fault root set disagrees"
        )
    (
        target_package_verifier,
        target_cell_verifier,
        verifier,
    ) = _implementations(
        target_package_verifier_path=target_package_verifier_path,
        target_cell_verifier_path=target_cell_verifier_path,
        verifier_path=verifier_path,
    )
    if (
        _regular(
            root / "target-package-verifier.py",
            "preserved target package verifier",
        )
        != target_package_verifier
        or _regular(root / "target-cell-verifier.py", "preserved target cell verifier")
        != target_cell_verifier
        or _regular(root / "verifier.py", "preserved package fault verifier")
        != verifier
    ):
        raise ProductionNegativePackageFaultError(
            "preserved implementation disagrees"
        )
    result_payload = _regular(root / "negative-cell-result.json", "negative result")
    try:
        results = decode_negative_acceptance_results(result_payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativePackageFaultError(
            "negative result is invalid"
        ) from exc
    if len(results) != 1 or results[0].cell not in _CELLS:
        raise ProductionNegativePackageFaultError(
            "negative result must contain exactly one N09 or N10 result"
        )
    result = results[0]
    if result.source is not NegativeAcceptanceSource.DISPOSABLE_COPY:
        raise ProductionNegativePackageFaultError(
            "negative result source disagrees"
        )
    baseline = root / "baseline-package"
    faulted = root / "faulted-package"
    _verified_baseline(
        directory=baseline,
        target_cell_verifier_path=target_cell_verifier_path,
    )
    rejection_reason_code = _require_rejected(
        cell=result.cell,
        directory=faulted,
        target_cell_verifier_path=target_cell_verifier_path,
    )
    baseline_directories, baseline_payloads = _tree(
        baseline, "baseline target package"
    )
    faulted_directories, faulted_payloads = _tree(
        faulted, "faulted target package"
    )
    verification = _verification(
        cell=result.cell,
        baseline_payloads=baseline_payloads,
        faulted_payloads=faulted_payloads,
        injected_path=(
            _MISSING_PATH
            if result.cell is NegativeAcceptanceCell.MISSING_EVIDENCE
            else _SUBSTITUTED_PATH
        ),
        outer_manifest_consistent=(
            result.cell
            is NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION
        ),
        rejection_reason_code=rejection_reason_code,
        target_package_verifier=target_package_verifier,
        target_cell_verifier=target_cell_verifier,
        verifier=verifier,
    )
    if verification.result != result:
        raise ProductionNegativePackageFaultError(
            "replayed negative result disagrees"
        )
    evidence = _regular(root / "negative-cell-evidence.json", "negative evidence")
    if evidence != verification.evidence_payload:
        raise ProductionNegativePackageFaultError(
            "replayed negative evidence disagrees"
        )
    provenance = _regular(
        root / "negative-cell-provenance.json",
        "negative provenance",
    )
    expected_provenance = _provenance(
        verification=verification,
        baseline_directories=baseline_directories,
        baseline_payloads=baseline_payloads,
        faulted_directories=faulted_directories,
        faulted_payloads=faulted_payloads,
        target_package_verifier=target_package_verifier,
        target_cell_verifier=target_cell_verifier,
        verifier=verifier,
        result_payload=result_payload,
    )
    if provenance != expected_provenance:
        raise ProductionNegativePackageFaultError(
            "negative provenance disagrees"
        )
    payloads = {
        "negative-cell-evidence.json": evidence,
        "negative-cell-provenance.json": provenance,
        "negative-cell-result.json": result_payload,
        "target-cell-verifier.py": target_cell_verifier,
        "target-package-verifier.py": target_package_verifier,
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
    if _regular(root / "SHA256SUMS", "package manifest") != _manifest(payloads):
        raise ProductionNegativePackageFaultError(
            "negative package-fault manifest disagrees"
        )
    return ProductionNegativePackageFault(root, verification)
