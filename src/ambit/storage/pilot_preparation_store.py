"""Immutable ordinary-user preparation of one deterministic identity pilot."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from ..pilot_preparation import (
    PilotPreparationConfiguration,
    PilotPreparationError,
    build_pilot_preparation,
)
from .pilot_batch_artifact_store import (
    PilotBatchArtifactStoreError,
    materialize_pilot_batch_artifact,
)


PILOT_PREPARATION_MANIFEST_SCHEMA_V01 = "ambit.pilot-preparation-manifest/v0.1"
_MAX_SOURCE_BYTES = 1_073_741_824


class PilotPreparationStoreError(RuntimeError):
    """Raised when pilot input files cannot be frozen safely."""


@dataclass(frozen=True)
class PilotPreparationSources:
    gate: Path
    sif: Path
    input_file: Path
    harness: Path
    collector: Path
    bpf_object: Path


@dataclass(frozen=True)
class PilotPreparationFiles:
    run_root: Path
    coordination_root: Path
    workload_output: Path
    qualified_gate: Path
    qualified_sif: Path
    qualified_input: Path
    batch_script: Path
    batch_plan: Path
    batch_manifest: Path
    ansible_harness: Path
    ansible_deployment_plan: Path
    ansible_batch_plan: Path
    ansible_collector: Path
    ansible_bpf_object: Path
    manifest: Path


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


def _exists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _private_directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError as exc:
        raise PilotPreparationStoreError(
            f"private run parent is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise PilotPreparationStoreError(
            f"private run parent is unsafe: {path}"
        )


def _source(path: Path, expected: str) -> bytes:
    if not isinstance(path, Path) or not path.is_absolute():
        raise PilotPreparationStoreError("source path must be absolute")
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotPreparationStoreError(f"source is missing: {path}") from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.geteuid()
        or before.st_size <= 0
        or before.st_size > _MAX_SOURCE_BYTES
    ):
        raise PilotPreparationStoreError(f"source is unsafe: {path}")
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            os.close(descriptor)
            raise PilotPreparationStoreError(f"source changed while opening: {path}")
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(_MAX_SOURCE_BYTES + 1)
            after = os.fstat(handle.fileno())
    except PilotPreparationStoreError:
        raise
    except OSError as exc:
        raise PilotPreparationStoreError(f"cannot read source: {path}") from exc
    if (
        len(payload) != before.st_size
        or len(payload) > _MAX_SOURCE_BYTES
        or (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
    ):
        raise PilotPreparationStoreError(f"source changed while reading: {path}")
    if hashlib.sha256(payload).hexdigest() != expected:
        raise PilotPreparationStoreError(f"source digest mismatch: {path}")
    return payload


def _mkdir(path: Path) -> None:
    path.mkdir(mode=0o700)
    os.chmod(path, 0o700)


def _publish(path: Path, payload: bytes, mode: int) -> None:
    try:
        descriptor = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            mode,
        )
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise PilotPreparationStoreError(
            f"cannot publish preparation file: {path}"
        ) from exc


def _files(config: PilotPreparationConfiguration) -> PilotPreparationFiles:
    root = config.batch.run_root
    qualified = root / "qualified"
    ansible = root / "ansible-source"
    inputs = root / "input"
    return PilotPreparationFiles(
        run_root=root,
        coordination_root=config.batch.coordination_root,
        workload_output=config.batch.output_directory,
        qualified_gate=config.batch.gate_executable,
        qualified_sif=config.batch.sif_path,
        qualified_input=config.batch.input_path,
        batch_script=config.batch.batch_script_path,
        batch_plan=inputs / "pilot-batch-plan.json",
        batch_manifest=inputs / "pilot-batch-manifest.json",
        ansible_harness=ansible / "ambit-pilot-harness-v01.pyz",
        ansible_deployment_plan=ansible / "pilot-harness-deployment-plan.json",
        ansible_batch_plan=ansible / "pilot-batch-plan.json",
        ansible_collector=ansible / "ambit-process-collector-v01",
        ansible_bpf_object=ansible / "process_lifecycle_v01.bpf.o",
        manifest=root / "pilot-preparation-manifest.json",
    )


def materialize_pilot_preparation(
    configuration: PilotPreparationConfiguration,
    sources: PilotPreparationSources,
) -> PilotPreparationFiles:
    if not isinstance(sources, PilotPreparationSources):
        raise TypeError("sources must be PilotPreparationSources")
    try:
        prepared = build_pilot_preparation(configuration)
    except PilotPreparationError as exc:
        raise PilotPreparationStoreError("preparation configuration is invalid") from exc
    payloads = {
        "gate": _source(sources.gate, configuration.batch.gate_sha256),
        "sif": _source(sources.sif, configuration.batch.sif_sha256),
        "input": _source(sources.input_file, configuration.batch.input_sha256),
        "harness": _source(sources.harness, configuration.harness_sha256),
        "collector": _source(sources.collector, configuration.collector_sha256),
        "bpf": _source(sources.bpf_object, configuration.bpf_object_sha256),
    }
    files = _files(configuration)
    _private_directory(files.run_root.parent)
    if _exists(files.run_root):
        raise PilotPreparationStoreError(
            f"run root already exists and will not be reused: {files.run_root}"
        )
    try:
        _mkdir(files.run_root)
        for directory in (
            files.run_root / "input",
            files.coordination_root,
            files.workload_output,
            files.run_root / "qualified",
            files.run_root / "ansible-source",
        ):
            _mkdir(directory)
        _publish(files.qualified_gate, payloads["gate"], 0o555)
        _publish(files.qualified_sif, payloads["sif"], 0o444)
        _publish(files.qualified_input, payloads["input"], 0o444)
        batch_files = materialize_pilot_batch_artifact(prepared.batch)
        _publish(files.ansible_harness, payloads["harness"], 0o555)
        _publish(
            files.ansible_deployment_plan,
            prepared.deployment_plan_bytes,
            0o400,
        )
        _publish(files.ansible_batch_plan, prepared.batch.plan_bytes, 0o400)
        _publish(files.ansible_collector, payloads["collector"], 0o555)
        _publish(files.ansible_bpf_object, payloads["bpf"], 0o444)
    except (OSError, PilotBatchArtifactStoreError) as exc:
        raise PilotPreparationStoreError(
            f"pilot preparation failed; incomplete run retained: {files.run_root}"
        ) from exc

    evidence_files = (
        files.qualified_gate,
        files.qualified_sif,
        files.qualified_input,
        batch_files.script,
        batch_files.plan,
        batch_files.manifest,
        files.ansible_harness,
        files.ansible_deployment_plan,
        files.ansible_batch_plan,
        files.ansible_collector,
        files.ansible_bpf_object,
    )
    manifest = _canonical(
        {
            "batch_plan_sha256": prepared.batch.plan_sha256,
            "deployment_plan_sha256": prepared.deployment_plan_sha256,
            "files": [
                {
                    "mode": stat.S_IMODE(path.stat().st_mode),
                    "path": str(path.relative_to(files.run_root)),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "size_bytes": path.stat().st_size,
                }
                for path in evidence_files
            ],
            "run_id": configuration.batch.run_id,
            "schema_version": PILOT_PREPARATION_MANIFEST_SCHEMA_V01,
            "status": "complete",
        }
    )
    _publish(files.manifest, manifest, 0o400)
    return files
