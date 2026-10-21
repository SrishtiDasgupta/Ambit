"""Atomic, source-bound N05 pre-release cancellation package."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_cancellation_verifier import (
    VerifiedProductionNegativeCancellation,
    verify_production_negative_cancellation_source,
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


PRODUCTION_NEGATIVE_CANCELLATION_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-cancellation-package-provenance/v0.1"
)
_ROOT_NAMES = {
    "SHA256SUMS",
    "negative-cell-evidence.json",
    "negative-cell-provenance.json",
    "negative-cell-result.json",
    "source",
    "verifier.py",
}
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024


class ProductionNegativeCancellationPackageError(ValueError):
    """Raised when an N05 package cannot prove cancellation before release."""


@dataclass(frozen=True)
class ProductionNegativeCancellationPackage:
    directory: Path
    result: NegativeAcceptanceCellResult
    source: VerifiedProductionNegativeCancellation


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
        raise ProductionNegativeCancellationPackageError(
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
        raise ProductionNegativeCancellationPackageError(
            f"{field} changed while read"
        )
    return payload


def _tree(
    root: Path, field: str
) -> tuple[tuple[str, ...], dict[str, bytes]]:
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionNegativeCancellationPackageError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeCancellationPackageError(f"{field} is unsafe")
    directories: list[str] = []
    payloads: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        observed = path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            raise ProductionNegativeCancellationPackageError(
                f"{field} contains a symlink"
            )
        if stat.S_ISDIR(observed.st_mode):
            directories.append(relative)
        elif stat.S_ISREG(observed.st_mode):
            payloads[relative] = _regular(
                path, f"{field} {relative}", allow_empty=True
            )
        else:
            raise ProductionNegativeCancellationPackageError(
                f"{field} contains an unsafe entry"
            )
    return tuple(directories), payloads


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_CLOEXEC", 0),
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
    destination: Path,
    directories: tuple[str, ...],
    payloads: dict[str, bytes],
) -> None:
    destination.mkdir(mode=0o700)
    for relative in sorted(directories, key=lambda item: (item.count("/"), item)):
        (destination / relative).mkdir(mode=0o700)
    for relative, payload in payloads.items():
        _write_once(destination / relative, payload)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _bound_verifier(path: Path) -> bytes:
    payload = _regular(Path(path), "N05 verifier")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.production_negative_cancellation_verifier",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeCancellationPackageError(
            "N05 verifier disagrees with loaded implementation"
        ) from exc


def _verify_source(path: Path) -> VerifiedProductionNegativeCancellation:
    try:
        return verify_production_negative_cancellation_source(path)
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionNegativeCancellationPackageError(
            "N05 source replay failed"
        ) from exc


def _result(
    source: VerifiedProductionNegativeCancellation,
    verifier_sha256: str,
) -> NegativeAcceptanceCellResult:
    evidence_payload = _regular(
        source.directory / "negative-cell-evidence.json",
        "N05 source evidence",
    )
    return NegativeAcceptanceCellResult(
        cell=NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION,
        source=NegativeAcceptanceSource.NATIVE_PLATFORM,
        observed_outcome=NegativeAcceptanceOutcome.CANCELLED_BEFORE_RELEASE,
        evidence_schema_version=source.evidence.schema_version,
        evidence_sha256=_sha256(evidence_payload),
        verifier_sha256=verifier_sha256,
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )


def _decode_result(payload: bytes) -> NegativeAcceptanceCellResult:
    try:
        values = decode_negative_acceptance_results(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeCancellationPackageError(
            "N05 result is invalid"
        ) from exc
    if len(values) != 1:
        raise ProductionNegativeCancellationPackageError("N05 result is invalid")
    result = values[0]
    if (
        result.cell is not NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION
        or result.source is not NegativeAcceptanceSource.NATIVE_PLATFORM
        or result.observed_outcome
        is not NegativeAcceptanceOutcome.CANCELLED_BEFORE_RELEASE
        or result.disposition is not NegativeAcceptanceDisposition.PASSED
        or result.reason_code is not None
    ):
        raise ProductionNegativeCancellationPackageError("N05 result disagrees")
    return result


def _provenance(
    *,
    source: VerifiedProductionNegativeCancellation,
    source_file_count: int,
    verifier_payload: bytes,
    result_payload: bytes,
) -> bytes:
    return _canonical(
        {
            "schema_version": (
                PRODUCTION_NEGATIVE_CANCELLATION_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "run_id": source.evidence.run_id,
            "job_id": source.evidence.job_id,
            "step_id": source.evidence.step_id,
            "source_file_count": source_file_count,
            "source_tree_manifest_sha256": source.source_manifest_sha256,
            "accounting_attempts": source.accounting_attempts,
            "verifier_sha256": _sha256(verifier_payload),
            "evidence_sha256": _sha256(
                _regular(
                    source.directory / "negative-cell-evidence.json",
                    "N05 source evidence",
                )
            ),
            "result_sha256": _sha256(result_payload),
        }
    )


def materialize_production_negative_cancellation_package(
    *,
    cancellation_source: Path,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativeCancellationPackage:
    """Copy exact N05 evidence, replay it, and publish the manifest last."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ProductionNegativeCancellationPackageError(
            "destination must be absolute"
        )
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionNegativeCancellationPackageError(
            "destination parent must be a real directory"
        )
    source_root = Path(cancellation_source)
    source_directories, source_payloads = _tree(source_root, "N05 source")
    verified = _verify_source(source_root)
    verifier_payload = _bound_verifier(Path(verifier_path))
    result = _result(verified, _sha256(verifier_payload))
    result_payload = encode_negative_acceptance_results((result,))
    evidence_payload = source_payloads["negative-cell-evidence.json"]
    provenance_payload = _provenance(
        source=verified,
        source_file_count=len(source_payloads),
        verifier_payload=verifier_payload,
        result_payload=result_payload,
    )
    payloads = {
        "negative-cell-evidence.json": evidence_payload,
        "negative-cell-provenance.json": provenance_payload,
        "negative-cell-result.json": result_payload,
        "verifier.py": verifier_payload,
        **{f"source/{name}": payload for name, payload in source_payloads.items()},
    }
    try:
        partial.mkdir(mode=0o700)
        _copy_tree(partial / "source", source_directories, source_payloads)
        for name in (
            "negative-cell-evidence.json",
            "negative-cell-provenance.json",
            "negative-cell-result.json",
            "verifier.py",
        ):
            _write_once(partial / name, payloads[name])
        copied = _verify_source(partial / "source")
        if copied != VerifiedProductionNegativeCancellation(
            directory=partial / "source",
            evidence=verified.evidence,
            accounting_attempts=verified.accounting_attempts,
            source_manifest_sha256=verified.source_manifest_sha256,
        ):
            raise ProductionNegativeCancellationPackageError(
                "copied N05 source replay disagrees"
            )
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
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
    return ProductionNegativeCancellationPackage(
        directory=output,
        result=result,
        source=VerifiedProductionNegativeCancellation(
            directory=output / "source",
            evidence=verified.evidence,
            accounting_attempts=verified.accounting_attempts,
            source_manifest_sha256=verified.source_manifest_sha256,
        ),
    )


def verify_production_negative_cancellation_package(
    *,
    directory: Path,
    verifier_path: Path,
) -> ProductionNegativeCancellationPackage:
    """Re-hash every packaged byte and semantically replay the copied source."""

    root = Path(directory)
    _, package_payloads = _tree(root, "N05 package")
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise ProductionNegativeCancellationPackageError(
            "N05 package is unavailable"
        ) from exc
    if names != _ROOT_NAMES:
        raise ProductionNegativeCancellationPackageError(
            "N05 package root disagrees"
        )
    verifier_payload = _bound_verifier(Path(verifier_path))
    if _regular(root / "verifier.py", "preserved N05 verifier") != verifier_payload:
        raise ProductionNegativeCancellationPackageError(
            "preserved verifier disagrees with loaded implementation"
        )
    source = _verify_source(root / "source")
    result_payload = _regular(root / "negative-cell-result.json", "N05 result")
    result = _decode_result(result_payload)
    expected_result = _result(source, _sha256(verifier_payload))
    if result != expected_result:
        raise ProductionNegativeCancellationPackageError(
            "replayed N05 result disagrees"
        )
    evidence_payload = _regular(
        root / "negative-cell-evidence.json", "N05 evidence"
    )
    source_evidence = _regular(
        root / "source" / "negative-cell-evidence.json",
        "N05 source evidence",
    )
    if evidence_payload != source_evidence:
        raise ProductionNegativeCancellationPackageError(
            "replayed N05 evidence disagrees"
        )
    _, source_payloads = _tree(root / "source", "N05 source")
    provenance_payload = _regular(
        root / "negative-cell-provenance.json", "N05 provenance"
    )
    if provenance_payload != _provenance(
        source=source,
        source_file_count=len(source_payloads),
        verifier_payload=verifier_payload,
        result_payload=result_payload,
    ):
        raise ProductionNegativeCancellationPackageError(
            "N05 provenance disagrees"
        )
    package_payloads.pop("SHA256SUMS", None)
    if _regular(root / "SHA256SUMS", "SHA256SUMS") != _manifest(package_payloads):
        raise ProductionNegativeCancellationPackageError(
            "N05 package manifest disagrees"
        )
    return ProductionNegativeCancellationPackage(root, result, source)
