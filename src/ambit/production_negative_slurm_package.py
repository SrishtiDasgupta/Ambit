"""Atomic, independently replayed N01--N03 Slurm cell packages."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_slurm_verifier import (
    ProductionNegativeSlurmVerification,
    ProductionNegativeSlurmVerifierError,
    verify_delayed_terminal_accounting,
    verify_exhausted_terminal_accounting,
    verify_terminal_source_substitution,
    verify_verified_empty_final_job,
)
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.production_negative_acceptance import (
    PERMITTED_SOURCES_BY_CELL,
    NegativeAcceptanceCell,
    NegativeAcceptanceSource,
)
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_results,
    encode_negative_acceptance_results,
)


PRODUCTION_NEGATIVE_SLURM_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-slurm-package-provenance/v0.1"
)
_CELLS = frozenset(
    {
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
    }
)
_ROOT_FILES = {
    "negative-cell-evidence.json",
    "negative-cell-result.json",
    "negative-cell-provenance.json",
    "verifier.py",
}
_MAX_FILE_BYTES = 1024 * 1024 * 1024


class ProductionNegativeSlurmPackageError(ValueError):
    """Raised when an N01--N04 package cannot be proven exact."""


@dataclass(frozen=True)
class ProductionNegativeSlurmPackage:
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
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionNegativeSlurmPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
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
        raise ProductionNegativeSlurmPackageError(
            f"{field} is unavailable or unsafe"
        ) from exc
    finally:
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
        raise ProductionNegativeSlurmPackageError(f"{field} changed while read")
    return payload


def _real_directory(path: Path, field: str) -> Path:
    value = Path(path)
    try:
        metadata = value.lstat()
    except OSError as exc:
        raise ProductionNegativeSlurmPackageError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeSlurmPackageError(f"{field} is unsafe")
    return value


def _source_tree(root: Path) -> tuple[tuple[str, ...], dict[str, bytes]]:
    source = _real_directory(root, "Slurm source")
    directories: list[str] = []
    payloads: dict[str, bytes] = {}
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source).as_posix()
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode):
            raise ProductionNegativeSlurmPackageError(
                "Slurm source contains a symlink"
            )
        if stat.S_ISDIR(metadata.st_mode):
            directories.append(relative)
        elif stat.S_ISREG(metadata.st_mode):
            payloads[relative] = _regular(path, relative, allow_empty=True)
        else:
            raise ProductionNegativeSlurmPackageError(
                "Slurm source contains an unsafe entry"
            )
    return tuple(directories), payloads


def _tree_manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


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


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _bound_verifier(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_slurm_verifier",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeSlurmPackageError(
            "verifier source disagrees with loaded implementation"
        ) from exc


def _source_name(cell: NegativeAcceptanceCell) -> str:
    return (
        "source.partial"
        if cell
        in {
            NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
            NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
        }
        else "source"
    )


def _verify_cell(
    *,
    cell: NegativeAcceptanceCell,
    directory: Path,
    source: NegativeAcceptanceSource,
    verifier_sha256: str,
) -> ProductionNegativeSlurmVerification:
    functions = {
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING: (
            verify_delayed_terminal_accounting
        ),
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING: (
            verify_exhausted_terminal_accounting
        ),
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB: (
            verify_verified_empty_final_job
        ),
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION: (
            verify_terminal_source_substitution
        ),
    }
    try:
        function = functions[cell]
        return function(
            directory=directory,
            source=source,
            verifier_sha256=verifier_sha256,
        )
    except KeyError as exc:
        raise ProductionNegativeSlurmPackageError(
            "cell is not an N01--N04 Slurm cell"
        ) from exc
    except ProductionNegativeSlurmVerifierError as exc:
        raise ProductionNegativeSlurmPackageError(
            "negative Slurm cell verification failed"
        ) from exc


def _provenance(
    *,
    verification: ProductionNegativeSlurmVerification,
    source_directories: tuple[str, ...],
    source_payloads: dict[str, bytes],
    verifier_payload: bytes,
    result_payload: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_SLURM_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "cell": verification.result.cell.value,
            "source": verification.result.source.value,
            "source_directories": list(source_directories),
            "source_file_count": len(source_payloads),
            "source_tree_manifest_sha256": _sha256(
                _tree_manifest(source_payloads)
            ),
            "verifier_sha256": _sha256(verifier_payload),
            "evidence_sha256": _sha256(verification.evidence_payload),
            "result_sha256": _sha256(result_payload),
        }
    )


def verify_production_negative_slurm_source(
    *,
    cell: NegativeAcceptanceCell,
    slurm_source: Path,
    source: NegativeAcceptanceSource,
    verifier_path: Path,
) -> ProductionNegativeSlurmVerification:
    """Replay one declared N01--N04 source before package creation."""

    if (
        cell not in _CELLS
        or not isinstance(source, NegativeAcceptanceSource)
        or source not in PERMITTED_SOURCES_BY_CELL[cell]
    ):
        raise ProductionNegativeSlurmPackageError(
            "cell or evidence source is invalid"
        )
    source_root = _real_directory(Path(slurm_source), "Slurm source")
    verifier_payload = _bound_verifier(
        _regular(Path(verifier_path), "verifier")
    )
    return _verify_cell(
        cell=cell,
        directory=source_root,
        source=source,
        verifier_sha256=_sha256(verifier_payload),
    )


def materialize_production_negative_slurm_package(
    *,
    cell: NegativeAcceptanceCell,
    slurm_source: Path,
    source: NegativeAcceptanceSource,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativeSlurmPackage:
    """Copy all cell evidence and publish only after semantic replay."""

    if (
        cell not in _CELLS
        or not isinstance(source, NegativeAcceptanceSource)
        or source not in PERMITTED_SOURCES_BY_CELL[cell]
    ):
        raise ProductionNegativeSlurmPackageError(
            "cell or evidence source is invalid"
        )
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativeSlurmPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativeSlurmPackageError(
            "destination parent must be a real directory"
        )
    source_root = _real_directory(Path(slurm_source), "Slurm source")
    source_directories, source_payloads = _source_tree(source_root)
    verifier_payload = _bound_verifier(
        _regular(Path(verifier_path), "verifier")
    )
    verification = _verify_cell(
        cell=cell,
        directory=source_root,
        source=source,
        verifier_sha256=_sha256(verifier_payload),
    )
    result_payload = encode_negative_acceptance_results(
        (verification.result,)
    )
    provenance_payload = _provenance(
        verification=verification,
        source_directories=source_directories,
        source_payloads=source_payloads,
        verifier_payload=verifier_payload,
        result_payload=result_payload,
    )
    source_name = _source_name(cell)
    payloads = {
        "negative-cell-evidence.json": verification.evidence_payload,
        "negative-cell-result.json": result_payload,
        "negative-cell-provenance.json": provenance_payload,
        "verifier.py": verifier_payload,
        **{
            f"{source_name}/{name}": payload
            for name, payload in source_payloads.items()
        },
    }
    try:
        partial.mkdir(mode=0o700)
        copied_root = partial / source_name
        copied_root.mkdir(mode=0o700)
        for relative in source_directories:
            (copied_root / relative).mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write_once(partial / name, payload)
        copied = _verify_cell(
            cell=cell,
            directory=copied_root,
            source=source,
            verifier_sha256=_sha256(verifier_payload),
        )
        if copied != verification:
            raise ProductionNegativeSlurmPackageError(
                "copied Slurm evidence replay disagrees"
            )
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        partial_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(partial_descriptor)
        finally:
            os.close(partial_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionNegativeSlurmPackage(output, verification)


def verify_production_negative_slurm_package(
    *,
    directory: Path,
    verifier_path: Path,
) -> ProductionNegativeSlurmPackage:
    """Re-hash all copied bytes and rerun the cell-specific verifier."""

    root = _real_directory(Path(directory), "negative Slurm package")
    try:
        result_payload = _regular(
            root / "negative-cell-result.json",
            "negative cell result",
        )
        results = decode_negative_acceptance_results(result_payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeSlurmPackageError(
            "negative cell result is invalid"
        ) from exc
    if len(results) != 1 or results[0].cell not in _CELLS:
        raise ProductionNegativeSlurmPackageError(
            "negative cell result must contain exactly one N01--N04 result"
        )
    result = results[0]
    source_name = _source_name(result.cell)
    if {item.name for item in root.iterdir()} != _ROOT_FILES | {
        "SHA256SUMS",
        source_name,
    }:
        raise ProductionNegativeSlurmPackageError(
            "negative Slurm package root file set is invalid"
        )
    source_directories, source_payloads = _source_tree(root / source_name)
    verifier_payload = _bound_verifier(
        _regular(Path(verifier_path), "verifier")
    )
    preserved_verifier = _regular(root / "verifier.py", "preserved verifier")
    if preserved_verifier != verifier_payload:
        raise ProductionNegativeSlurmPackageError(
            "preserved verifier disagrees with loaded implementation"
        )
    verification = _verify_cell(
        cell=result.cell,
        directory=root / source_name,
        source=result.source,
        verifier_sha256=_sha256(verifier_payload),
    )
    if verification.result != result:
        raise ProductionNegativeSlurmPackageError(
            "replayed negative cell result disagrees"
        )
    evidence_payload = _regular(
        root / "negative-cell-evidence.json",
        "negative cell evidence",
    )
    if evidence_payload != verification.evidence_payload:
        raise ProductionNegativeSlurmPackageError(
            "replayed negative cell evidence disagrees"
        )
    provenance_payload = _regular(
        root / "negative-cell-provenance.json",
        "negative cell provenance",
    )
    expected_provenance = _provenance(
        verification=verification,
        source_directories=source_directories,
        source_payloads=source_payloads,
        verifier_payload=verifier_payload,
        result_payload=result_payload,
    )
    if provenance_payload != expected_provenance:
        raise ProductionNegativeSlurmPackageError(
            "negative cell provenance disagrees"
        )
    payloads = {
        "negative-cell-evidence.json": evidence_payload,
        "negative-cell-result.json": result_payload,
        "negative-cell-provenance.json": provenance_payload,
        "verifier.py": preserved_verifier,
        **{
            f"{source_name}/{name}": payload
            for name, payload in source_payloads.items()
        },
    }
    if _regular(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise ProductionNegativeSlurmPackageError(
            "negative Slurm package manifest disagrees"
        )
    return ProductionNegativeSlurmPackage(root, verification)
