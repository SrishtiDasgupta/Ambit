"""Semantic assembly of the exact-ten production negative campaign."""

from __future__ import annotations

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .production_negative_acceptance_package import (
    NegativeAcceptanceEvidenceSource,
    NegativeAcceptanceVerifierSource,
    ProductionNegativeAcceptancePackage,
    materialize_production_negative_acceptance_package,
    verify_production_negative_acceptance_package,
)
from .production_negative_cancellation_package import (
    verify_production_negative_cancellation_package,
)
from .production_negative_collector_failure_package import (
    verify_production_negative_collector_failure_package,
)
from .production_negative_interruption_package import (
    verify_production_negative_interruption_package,
)
from .production_negative_sensor_bundle_fault import (
    verify_production_negative_sensor_bundle_fault,
)
from .production_negative_slurm_package import (
    verify_production_negative_slurm_package,
)
from .production_negative_timeout_package import (
    verify_production_negative_timeout_package,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptancePlan,
)
from .storage.json_production_negative_acceptance import (
    decode_negative_acceptance_plan,
    decode_negative_acceptance_results,
)


class ProductionNegativeAcceptanceAssemblyError(ValueError):
    """Raised when the ten source packages cannot support one campaign."""


@dataclass(frozen=True)
class NegativeAcceptancePackageSource:
    cell: NegativeAcceptanceCell
    directory: Path
    manifest_sha256: str


@dataclass(frozen=True)
class NegativeAcceptanceReplayImplementations:
    slurm_verifier: Path
    cancellation_verifier: Path
    timeout_verifier: Path
    collector_failure_verifier: Path
    interruption_target_verifier: Path
    interruption_verifier: Path
    sensor_bundle_target_verifier: Path
    sensor_bundle_fault_verifier: Path


_SLURM_CELLS = frozenset(tuple(NegativeAcceptanceCell)[:4])
_SENSOR_BUNDLE_CELLS = frozenset(tuple(NegativeAcceptanceCell)[8:])
_EVIDENCE_RELATIVE_PATHS = {
    NegativeAcceptanceCell.WORKLOAD_TIMEOUT: Path(
        "source/timeout-evidence.json"
    ),
    NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE: Path(
        "source/collector-failure-evidence.json"
    ),
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _regular(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionNegativeAcceptanceAssemblyError(
            f"{field} is unavailable or unsafe"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise OSError("unsafe")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    except OSError as exc:
        raise ProductionNegativeAcceptanceAssemblyError(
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
        raise ProductionNegativeAcceptanceAssemblyError(
            f"{field} changed while read"
        )
    return payload


def _require_sources(
    package_sources: tuple[NegativeAcceptancePackageSource, ...],
) -> None:
    expected_cells = tuple(NegativeAcceptanceCell)
    if (
        not isinstance(package_sources, tuple)
        or any(
            not isinstance(item, NegativeAcceptancePackageSource)
            for item in package_sources
        )
        or tuple(item.cell for item in package_sources) != expected_cells
    ):
        raise ProductionNegativeAcceptanceAssemblyError(
            "package sources must exactly match the frozen cells in order"
        )


def _evidence_path(source: NegativeAcceptancePackageSource) -> Path:
    relative = _EVIDENCE_RELATIVE_PATHS.get(
        source.cell,
        Path("negative-cell-evidence.json"),
    )
    return Path(source.directory) / relative


def _replay_source(
    source: NegativeAcceptancePackageSource,
    implementations: NegativeAcceptanceReplayImplementations,
) -> NegativeAcceptanceCellResult:
    cell = source.cell
    directory = Path(source.directory)
    manifest_before = _regular(
        directory / "SHA256SUMS", f"{cell.value} source manifest"
    )
    if (
        _SHA256.fullmatch(source.manifest_sha256) is None
        or hashlib.sha256(manifest_before).hexdigest()
        != source.manifest_sha256
    ):
        raise ProductionNegativeAcceptanceAssemblyError(
            f"{cell.value} source manifest digest disagrees"
        )
    if cell in _SLURM_CELLS:
        replayed = verify_production_negative_slurm_package(
            directory=directory,
            verifier_path=implementations.slurm_verifier,
        )
        result = replayed.verification.result
    elif cell is NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION:
        replayed = verify_production_negative_cancellation_package(
            directory=directory,
            verifier_path=implementations.cancellation_verifier,
        )
        result = replayed.result
    elif cell is NegativeAcceptanceCell.WORKLOAD_TIMEOUT:
        replayed = verify_production_negative_timeout_package(
            directory,
            verifier_path=implementations.timeout_verifier,
        )
        result = replayed.result
    elif cell is NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE:
        replayed = verify_production_negative_collector_failure_package(
            directory,
            verifier_path=implementations.collector_failure_verifier,
        )
        result = replayed.result
    elif cell is NegativeAcceptanceCell.INTERRUPTED_PUBLICATION:
        replayed = verify_production_negative_interruption_package(
            directory=directory,
            target_verifier_path=(
                implementations.interruption_target_verifier
            ),
            verifier_path=implementations.interruption_verifier,
        )
        result = replayed.result
    elif cell in _SENSOR_BUNDLE_CELLS:
        replayed = verify_production_negative_sensor_bundle_fault(
            directory=directory,
            target_verifier_path=(
                implementations.sensor_bundle_target_verifier
            ),
            verifier_path=implementations.sensor_bundle_fault_verifier,
        )
        result = replayed.verification.result
    else:  # pragma: no cover - enum exhaustiveness guard
        raise ProductionNegativeAcceptanceAssemblyError(
            f"unsupported negative cell: {cell.value}"
        )
    if result.cell != cell:
        raise ProductionNegativeAcceptanceAssemblyError(
            f"{cell.value} replayed result disagrees with declared cell"
        )
    manifest_after = _regular(
        directory / "SHA256SUMS", f"{cell.value} source manifest"
    )
    if manifest_after != manifest_before:
        raise ProductionNegativeAcceptanceAssemblyError(
            f"{cell.value} source manifest changed during replay"
        )
    return result


def assemble_production_negative_acceptance_package(
    *,
    plan: NegativeAcceptancePlan,
    package_sources: tuple[NegativeAcceptancePackageSource, ...],
    implementations: NegativeAcceptanceReplayImplementations,
    evaluator_path: Path,
    destination: Path,
) -> ProductionNegativeAcceptancePackage:
    """Replay every source package, then atomically publish one exact campaign."""

    if not isinstance(plan, NegativeAcceptancePlan):
        raise ProductionNegativeAcceptanceAssemblyError("plan is invalid")
    _require_sources(package_sources)
    if not isinstance(implementations, NegativeAcceptanceReplayImplementations):
        raise ProductionNegativeAcceptanceAssemblyError(
            "replay implementations are invalid"
        )

    results = tuple(
        _replay_source(source, implementations) for source in package_sources
    )
    if tuple((item.cell, item.source) for item in results) != plan.sources:
        raise ProductionNegativeAcceptanceAssemblyError(
            "replayed result sources disagree with the frozen plan"
        )
    evidence_sources = tuple(
        NegativeAcceptanceEvidenceSource(
            source.cell,
            _evidence_path(source),
        )
        for source in package_sources
    )
    verifier_sources = tuple(
        NegativeAcceptanceVerifierSource(
            source.cell,
            Path(source.directory) / "verifier.py",
        )
        for source in package_sources
    )
    return materialize_production_negative_acceptance_package(
        plan=plan,
        results=results,
        evidence_sources=evidence_sources,
        verifier_sources=verifier_sources,
        evaluator_path=Path(evaluator_path),
        destination=Path(destination),
    )


def verify_production_negative_acceptance_assembly(
    *,
    directory: Path,
    package_sources: tuple[NegativeAcceptancePackageSource, ...],
    implementations: NegativeAcceptanceReplayImplementations,
    evaluator_path: Path,
) -> ProductionNegativeAcceptancePackage:
    """Replay all ten source packages and compare them with the sealed campaign."""

    _require_sources(package_sources)
    if not isinstance(implementations, NegativeAcceptanceReplayImplementations):
        raise ProductionNegativeAcceptanceAssemblyError(
            "replay implementations are invalid"
        )
    package = verify_production_negative_acceptance_package(
        directory=Path(directory),
        evaluator_path=Path(evaluator_path),
    )
    try:
        plan = decode_negative_acceptance_plan(
            _regular(
                Path(directory) / "negative-acceptance-plan.json",
                "sealed negative acceptance plan",
            )
        )
        sealed_results = decode_negative_acceptance_results(
            _regular(
                Path(directory) / "negative-acceptance-results.json",
                "sealed negative acceptance results",
            )
        )
    except (TypeError, ValueError) as exc:
        raise ProductionNegativeAcceptanceAssemblyError(
            "sealed negative acceptance controls are invalid"
        ) from exc
    replayed_results = tuple(
        _replay_source(source, implementations) for source in package_sources
    )
    if replayed_results != sealed_results:
        raise ProductionNegativeAcceptanceAssemblyError(
            "replayed source results disagree with sealed campaign"
        )
    if tuple((item.cell, item.source) for item in replayed_results) != plan.sources:
        raise ProductionNegativeAcceptanceAssemblyError(
            "replayed result sources disagree with sealed plan"
        )
    return package
