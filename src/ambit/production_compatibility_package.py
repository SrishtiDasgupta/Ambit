"""Atomic production package for one admitted sensor plan and epoch manifest."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .compatibility_manifest_materializer import (
    NormalizerMaterializationSource,
    materialize_compatibility_manifest,
)
from .production_sensor_bundle_admission import AdmittedProductionSensorBundle
from .schemas.compatibility_manifest import (
    CompatibilityManifest,
    NodePlatformIdentity,
)
from .schemas.run_artifacts import VersionedReference
from .storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
    read_compatibility_manifest,
)
from .storage.json_sensor_bundle import (
    encode_sensor_bundle_plan,
    read_sensor_bundle_plan,
    write_sensor_bundle_plan,
)


class ProductionCompatibilityPackageError(ValueError):
    """Raised when a production compatibility package cannot be proven exact."""


@dataclass(frozen=True)
class ProductionCompatibilityContext:
    run_id: str
    created_at_utc: datetime
    code_commit: str
    cluster_name: str
    nodes: tuple[NodePlatformIdentity, ...]
    slurm_version: str
    apptainer_version: str
    normalizers: tuple[NormalizerMaterializationSource, ...]
    graph_builder: VersionedReference
    graph_builder_path: Path
    graph_schema: str
    contract_evaluator: VersionedReference | None = None
    contract_evaluator_path: Path | None = None
    contract_schema: str | None = None


@dataclass(frozen=True)
class ProductionCompatibilityPackage:
    directory: Path
    compatibility_manifest: CompatibilityManifest


_PAYLOAD_NAMES = (
    "compatibility-manifest.json",
    "sensor-bundle-plan.json",
)


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ProductionCompatibilityPackageError(
            f"{field} must be a readable regular file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ProductionCompatibilityPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    if (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    ) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ProductionCompatibilityPackageError(f"{field} changed while read")
    return b"".join(chunks)


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _write_once(path: Path, payload: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _materialize_manifest(
    *,
    plan_path: Path,
    admitted: AdmittedProductionSensorBundle,
    context: ProductionCompatibilityContext,
    destination: Path | None,
) -> CompatibilityManifest:
    if not isinstance(admitted, AdmittedProductionSensorBundle):
        raise ProductionCompatibilityPackageError("admitted bundle is invalid")
    if not isinstance(context, ProductionCompatibilityContext):
        raise ProductionCompatibilityPackageError("compatibility context is invalid")
    try:
        return materialize_compatibility_manifest(
            run_id=context.run_id,
            created_at_utc=context.created_at_utc,
            code_commit=context.code_commit,
            cluster_name=context.cluster_name,
            nodes=context.nodes,
            slurm_version=context.slurm_version,
            apptainer_version=context.apptainer_version,
            sensor_bundle_plan_path=plan_path,
            channels=admitted.materialization_sources,
            normalizers=context.normalizers,
            graph_builder=context.graph_builder,
            graph_builder_path=context.graph_builder_path,
            graph_schema=context.graph_schema,
            contract_evaluator=context.contract_evaluator,
            contract_evaluator_path=context.contract_evaluator_path,
            contract_schema=context.contract_schema,
            destination=destination,
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionCompatibilityPackageError(
            "production compatibility materialization failed"
        ) from exc


def materialize_production_compatibility_package(
    *,
    admitted: AdmittedProductionSensorBundle,
    context: ProductionCompatibilityContext,
    destination: Path,
) -> ProductionCompatibilityPackage:
    """Publish a manifest-last, write-once compatibility package."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise ProductionCompatibilityPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ProductionCompatibilityPackageError(
            "destination parent must be a real directory"
        )
    try:
        partial.mkdir(mode=0o700)
        os.chmod(partial, 0o700)
        plan_path = partial / "sensor-bundle-plan.json"
        compatibility_path = partial / "compatibility-manifest.json"
        write_sensor_bundle_plan(plan_path, admitted.plan)
        compatibility = _materialize_manifest(
            plan_path=plan_path,
            admitted=admitted,
            context=context,
            destination=compatibility_path,
        )
        payloads = {
            name: _regular_bytes(partial / name, name) for name in _PAYLOAD_NAMES
        }
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        directory_descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_descriptor)
        finally:
            os.close(directory_descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return ProductionCompatibilityPackage(output, compatibility)


def verify_production_compatibility_package(
    *,
    directory: Path,
    admitted: AdmittedProductionSensorBundle,
    context: ProductionCompatibilityContext,
) -> ProductionCompatibilityPackage:
    """Independently reconstruct and compare every package claim."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ProductionCompatibilityPackageError(
            "package root must be an absolute real directory"
        )
    try:
        observed_names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise ProductionCompatibilityPackageError("package cannot be listed") from exc
    expected_names = set(_PAYLOAD_NAMES) | {"SHA256SUMS"}
    if observed_names != expected_names:
        raise ProductionCompatibilityPackageError("package file set is invalid")
    payloads = {name: _regular_bytes(root / name, name) for name in _PAYLOAD_NAMES}
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise ProductionCompatibilityPackageError("package checksum manifest disagrees")
    try:
        plan = read_sensor_bundle_plan(root / "sensor-bundle-plan.json")
        observed = read_compatibility_manifest(
            root / "compatibility-manifest.json"
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ProductionCompatibilityPackageError(
            "package control artifact is invalid"
        ) from exc
    if plan != admitted.plan or encode_sensor_bundle_plan(plan) != payloads[
        "sensor-bundle-plan.json"
    ]:
        raise ProductionCompatibilityPackageError(
            "sensor bundle plan disagrees with admitted channels"
        )
    expected = _materialize_manifest(
        plan_path=root / "sensor-bundle-plan.json",
        admitted=admitted,
        context=context,
        destination=None,
    )
    if (
        observed != expected
        or encode_compatibility_manifest(expected)
        != payloads["compatibility-manifest.json"]
    ):
        raise ProductionCompatibilityPackageError(
            "compatibility manifest disagrees with exact production inputs"
        )
    return ProductionCompatibilityPackage(root, observed)
