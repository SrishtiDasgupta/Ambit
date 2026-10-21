"""Source-bound N08 package for interrupted sensor-bundle publication."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    ProductionSensorBundlePackageError,
    ProductionSensorBundlePublicationInspection,
    inspect_production_sensor_bundle_publication,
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


PRODUCTION_NEGATIVE_INTERRUPTION_EVIDENCE_SCHEMA_V01 = (
    "ambit.production-negative-interruption-evidence/v0.1"
)
PRODUCTION_NEGATIVE_INTERRUPTION_PROVENANCE_SCHEMA_V01 = (
    "ambit.production-negative-interruption-provenance/v0.1"
)
_ROOT_NAMES = {
    "SHA256SUMS",
    "negative-cell-evidence.json",
    "negative-cell-provenance.json",
    "negative-cell-result.json",
    "sources",
    "target-verifier.py",
    "verifier.py",
}
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024


class ProductionNegativeInterruptionPackageError(ValueError):
    """Raised when N08 evidence cannot prove immutable no-resume recovery."""


@dataclass(frozen=True)
class ProductionNegativeInterruptionPackage:
    directory: Path
    result: NegativeAcceptanceCellResult
    inspections: tuple[ProductionSensorBundlePublicationInspection, ...]


InterruptedSource = tuple[str, Path, Path, Path]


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
        raise ProductionNegativeInterruptionPackageError(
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
    if identity(before) != identity(after) or len(payload) != before.st_size:
        raise ProductionNegativeInterruptionPackageError(
            f"{field} changed while read"
        )
    return payload


def _tree(root: Path, field: str) -> tuple[tuple[str, ...], dict[str, bytes]]:
    try:
        metadata = root.lstat()
    except OSError as exc:
        raise ProductionNegativeInterruptionPackageError(
            f"{field} is unavailable"
        ) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
        raise ProductionNegativeInterruptionPackageError(f"{field} is unsafe")
    directories: list[str] = []
    payloads: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        observed = path.lstat()
        if stat.S_ISLNK(observed.st_mode):
            raise ProductionNegativeInterruptionPackageError(
                f"{field} contains a symlink"
            )
        if stat.S_ISDIR(observed.st_mode):
            directories.append(relative)
        elif stat.S_ISREG(observed.st_mode):
            payloads[relative] = _regular(
                path, f"{field} {relative}", allow_empty=True
            )
        else:
            raise ProductionNegativeInterruptionPackageError(
                f"{field} contains an unsafe entry"
            )
    return tuple(directories), payloads


def _tree_digest(payloads: dict[str, bytes]) -> str:
    return _sha256(
        _canonical(
            [
                {
                    "path": name,
                    "sha256": _sha256(payloads[name]),
                    "size_bytes": len(payloads[name]),
                }
                for name in sorted(payloads)
            ]
        )
    )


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
    destination: Path,
    directories: tuple[str, ...],
    payloads: dict[str, bytes],
) -> None:
    destination.mkdir(mode=0o700)
    for relative in sorted(directories, key=lambda item: (item.count("/"), item)):
        (destination / relative).mkdir(mode=0o700)
    for relative, payload in payloads.items():
        _write_once(destination / relative, payload)


def _manifest(root: Path) -> bytes:
    _, payloads = _tree(root, "N08 package")
    payloads.pop("SHA256SUMS", None)
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _bound(module_name: str, path: Path, field: str) -> bytes:
    payload = _regular(Path(path), field)
    try:
        return require_loaded_module_source(
            module_name=module_name,
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ProductionNegativeInterruptionPackageError(
            f"{field} disagrees with loaded implementation"
        ) from exc


def _implementations(
    target_verifier_path: Path, verifier_path: Path
) -> tuple[bytes, bytes]:
    return (
        _bound(
            "src.ambit.production_sensor_bundle_package",
            target_verifier_path,
            "target verifier",
        ),
        _bound(
            "src.ambit.production_negative_interruption_package",
            verifier_path,
            "N08 verifier",
        ),
    )


def _result(payload: bytes) -> NegativeAcceptanceCellResult:
    try:
        values = decode_negative_acceptance_results(payload)
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeInterruptionPackageError(
            "N08 result is invalid"
        ) from exc
    if len(values) != 1:
        raise ProductionNegativeInterruptionPackageError("N08 result is invalid")
    result = values[0]
    if (
        result.cell is not NegativeAcceptanceCell.INTERRUPTED_PUBLICATION
        or result.source is not NegativeAcceptanceSource.NATIVE_PLATFORM
        or result.observed_outcome
        is not NegativeAcceptanceOutcome.PARTIAL_CLASSIFIED_NO_RESUME
        or result.disposition is not NegativeAcceptanceDisposition.PASSED
        or result.reason_code is not None
    ):
        raise ProductionNegativeInterruptionPackageError("N08 result disagrees")
    return result


def _evidence(
    payload: bytes,
    inspections: tuple[ProductionSensorBundlePublicationInspection, ...],
) -> dict[str, object]:
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProductionNegativeInterruptionPackageError(
            "N08 evidence is invalid"
        ) from exc
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ProductionNegativeInterruptionPackageError("N08 evidence is invalid")
    expected_fields = {"schema_version", "run_id", "action", "milestones"}
    if set(value) != expected_fields or value.get("schema_version") != (
        PRODUCTION_NEGATIVE_INTERRUPTION_EVIDENCE_SCHEMA_V01
    ) or value.get("action") != "preserve-and-redispatch":
        raise ProductionNegativeInterruptionPackageError("N08 evidence disagrees")
    rows = value.get("milestones")
    if not isinstance(rows, list) or len(rows) != len(inspections):
        raise ProductionNegativeInterruptionPackageError("N08 evidence disagrees")
    run_ids = {item.run_id for item in inspections}
    if len(run_ids) != 1 or value.get("run_id") not in run_ids:
        raise ProductionNegativeInterruptionPackageError("N08 run disagrees")
    for row, inspection, milestone in zip(
        rows, inspections, PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    ):
        if (
            not isinstance(row, dict)
            or set(row)
            != {
                "milestone",
                "source_tree_sha256",
                "source_file_count",
                "interrupted_destination",
                "redispatch_destination",
            }
            or row.get("milestone") != milestone
            or inspection.milestone != milestone
            or row.get("source_tree_sha256") != inspection.tree_sha256
            or not isinstance(row.get("source_file_count"), int)
            or row["source_file_count"] < 1
        ):
            raise ProductionNegativeInterruptionPackageError(
                "N08 milestone evidence disagrees"
            )
        interrupted = Path(str(row.get("interrupted_destination")))
        redispatch = Path(str(row.get("redispatch_destination")))
        if (
            not interrupted.is_absolute()
            or not redispatch.is_absolute()
            or interrupted == redispatch
        ):
            raise ProductionNegativeInterruptionPackageError(
                "N08 redispatch identity is invalid"
            )
    return value


def verify_production_negative_interruption_package(
    *,
    directory: Path,
    target_verifier_path: Path,
    verifier_path: Path,
) -> ProductionNegativeInterruptionPackage:
    """Replay every copied N08 partial and its no-resume decision."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionNegativeInterruptionPackageError("N08 package is unsafe")
    if {item.name for item in root.iterdir()} != _ROOT_NAMES:
        raise ProductionNegativeInterruptionPackageError("N08 package set disagrees")
    if _regular(root / "SHA256SUMS", "N08 manifest") != _manifest(root):
        raise ProductionNegativeInterruptionPackageError("N08 manifest disagrees")
    target_payload, verifier_payload = _implementations(
        target_verifier_path, verifier_path
    )
    if (
        _regular(root / "target-verifier.py", "copied target verifier")
        != target_payload
        or _regular(root / "verifier.py", "copied N08 verifier")
        != verifier_payload
    ):
        raise ProductionNegativeInterruptionPackageError(
            "copied N08 implementation disagrees"
        )
    sources = root / "sources"
    if (
        sources.is_symlink()
        or not sources.is_dir()
        or {item.name for item in sources.iterdir()}
        != {
            f"{milestone}.partial"
            for milestone in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
        }
    ):
        raise ProductionNegativeInterruptionPackageError("N08 source set disagrees")
    inspections = tuple(
        inspect_production_sensor_bundle_publication(
            sources / f"{milestone}.partial"
        )
        for milestone in PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    )
    evidence_payload = _regular(
        root / "negative-cell-evidence.json", "N08 evidence"
    )
    evidence = _evidence(evidence_payload, inspections)
    for row, milestone in zip(
        evidence["milestones"],
        PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    ):
        _, files = _tree(
            sources / f"{milestone}.partial", f"copied {milestone} source"
        )
        if row["source_file_count"] != len(files):
            raise ProductionNegativeInterruptionPackageError(
                "N08 source file accounting disagrees"
            )
    result_payload = _regular(root / "negative-cell-result.json", "N08 result")
    result = _result(result_payload)
    if (
        result.evidence_schema_version
        != PRODUCTION_NEGATIVE_INTERRUPTION_EVIDENCE_SCHEMA_V01
        or result.evidence_sha256 != _sha256(evidence_payload)
        or result.verifier_sha256 != _sha256(verifier_payload)
    ):
        raise ProductionNegativeInterruptionPackageError("N08 result binding disagrees")
    provenance = _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_INTERRUPTION_PROVENANCE_SCHEMA_V01,
            "run_id": inspections[0].run_id,
            "evidence_sha256": _sha256(evidence_payload),
            "result_sha256": _sha256(result_payload),
            "target_verifier_sha256": _sha256(target_payload),
            "verifier_sha256": _sha256(verifier_payload),
        }
    )
    if _regular(
        root / "negative-cell-provenance.json", "N08 provenance"
    ) != provenance:
        raise ProductionNegativeInterruptionPackageError("N08 provenance disagrees")
    return ProductionNegativeInterruptionPackage(root, result, inspections)


def materialize_production_negative_interruption_package(
    *,
    interrupted_sources: tuple[InterruptedSource, ...],
    target_verifier_path: Path,
    verifier_path: Path,
    destination: Path,
) -> ProductionNegativeInterruptionPackage:
    """Copy and seal all four native interrupted publication stages."""

    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if (
        not output.is_absolute()
        or output == Path("/")
        or output.exists()
        or output.is_symlink()
        or partial.exists()
        or partial.is_symlink()
        or not output.parent.is_dir()
        or not isinstance(interrupted_sources, tuple)
        or tuple(item[0] for item in interrupted_sources)
        != PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    ):
        raise ProductionNegativeInterruptionPackageError(
            "N08 package inputs are invalid"
        )
    target_payload, verifier_payload = _implementations(
        target_verifier_path, verifier_path
    )
    inspected: list[ProductionSensorBundlePublicationInspection] = []
    source_trees: list[tuple[tuple[str, ...], dict[str, bytes]]] = []
    rows: list[dict[str, object]] = []
    run_id: str | None = None
    for milestone, source, interrupted, redispatch in interrupted_sources:
        source = Path(source)
        interrupted = Path(interrupted)
        redispatch = Path(redispatch)
        if (
            not interrupted.is_absolute()
            or not redispatch.is_absolute()
            or interrupted == redispatch
            or interrupted.exists()
            or interrupted.is_symlink()
            or redispatch.exists()
            or redispatch.is_symlink()
            or not source.name.startswith(f".{interrupted.name}.")
            or not source.name.endswith(".partial")
        ):
            raise ProductionNegativeInterruptionPackageError(
                "N08 redispatch boundary is invalid"
            )
        before = _tree(source, f"{milestone} source")
        inspection = inspect_production_sensor_bundle_publication(source)
        after = _tree(source, f"{milestone} source")
        if before != after or inspection.milestone != milestone:
            raise ProductionNegativeInterruptionPackageError(
                "N08 source changed or milestone disagrees"
            )
        run_id = run_id or inspection.run_id
        if inspection.run_id != run_id:
            raise ProductionNegativeInterruptionPackageError(
                "N08 sources do not share one run"
            )
        inspected.append(inspection)
        source_trees.append(before)
        rows.append(
            {
                "milestone": milestone,
                "source_tree_sha256": _tree_digest(before[1]),
                "source_file_count": len(before[1]),
                "interrupted_destination": str(interrupted),
                "redispatch_destination": str(redispatch),
            }
        )
    evidence_payload = _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_INTERRUPTION_EVIDENCE_SCHEMA_V01,
            "run_id": run_id,
            "action": "preserve-and-redispatch",
            "milestones": rows,
        }
    )
    result = NegativeAcceptanceCellResult(
        cell=NegativeAcceptanceCell.INTERRUPTED_PUBLICATION,
        source=NegativeAcceptanceSource.NATIVE_PLATFORM,
        observed_outcome=NegativeAcceptanceOutcome.PARTIAL_CLASSIFIED_NO_RESUME,
        evidence_schema_version=PRODUCTION_NEGATIVE_INTERRUPTION_EVIDENCE_SCHEMA_V01,
        evidence_sha256=_sha256(evidence_payload),
        verifier_sha256=_sha256(verifier_payload),
        disposition=NegativeAcceptanceDisposition.PASSED,
        reason_code=None,
    )
    result_payload = encode_negative_acceptance_results((result,))
    provenance_payload = _canonical(
        {
            "schema_version": PRODUCTION_NEGATIVE_INTERRUPTION_PROVENANCE_SCHEMA_V01,
            "run_id": run_id,
            "evidence_sha256": _sha256(evidence_payload),
            "result_sha256": _sha256(result_payload),
            "target_verifier_sha256": _sha256(target_payload),
            "verifier_sha256": _sha256(verifier_payload),
        }
    )
    partial.mkdir(mode=0o700)
    try:
        sources_root = partial / "sources"
        sources_root.mkdir(mode=0o700)
        for milestone, tree in zip(
            PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
            source_trees,
        ):
            _copy_tree(sources_root / f"{milestone}.partial", tree[0], tree[1])
        for name, payload in {
            "negative-cell-evidence.json": evidence_payload,
            "negative-cell-result.json": result_payload,
            "negative-cell-provenance.json": provenance_payload,
            "target-verifier.py": target_payload,
            "verifier.py": verifier_payload,
        }.items():
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", _manifest(partial))
        verify_production_negative_interruption_package(
            directory=partial,
            target_verifier_path=target_verifier_path,
            verifier_path=verifier_path,
        )
        os.rename(partial, output)
        return verify_production_negative_interruption_package(
            directory=output,
            target_verifier_path=target_verifier_path,
            verifier_path=verifier_path,
        )
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
