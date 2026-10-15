"""Atomic, source-verifying package for one experiment-readiness decision."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .experiment_readiness import evaluate_experiment_readiness
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.experiment_readiness import (
    ExperimentReadinessDecision,
    ExperimentReadinessInput,
)
from .storage.json_experiment_readiness import (
    decode_experiment_readiness_decision,
    decode_experiment_readiness_input,
    encode_experiment_readiness_decision,
    encode_experiment_readiness_input,
)


EXPERIMENT_READINESS_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.experiment-readiness-package-provenance/v0.1"
)
_ROOT_PAYLOADS = (
    "experiment-readiness-decision.json",
    "experiment-readiness-input.json",
    "experiment-readiness-provenance.json",
)


class ExperimentReadinessPackageError(ValueError):
    """Raised when readiness evidence cannot be independently proven exact."""


@dataclass(frozen=True)
class ExperimentReadinessArtifactSource:
    artifact_id: str
    path: Path


@dataclass(frozen=True)
class ExperimentReadinessPackage:
    directory: Path
    decision: ExperimentReadinessDecision


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _bound_evaluator(payload: bytes) -> bytes:
    try:
        return require_loaded_module_source(
            module_name="src.ambit.experiment_readiness",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise ExperimentReadinessPackageError(
            "evaluator source disagrees with loaded implementation"
        ) from exc


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ExperimentReadinessPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise ExperimentReadinessPackageError(
                f"{field} must be a regular file"
            )
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    before_identity = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
        before.st_ctime_ns,
    )
    after_identity = (
        after.st_dev,
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    )
    payload = b"".join(chunks)
    if before_identity != after_identity or len(payload) != before.st_size:
        raise ExperimentReadinessPackageError(f"{field} changed while read")
    return payload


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


def _canonical_json(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  {name}\n" for name in sorted(payloads)
    ).encode("ascii")


def _provenance(
    *,
    readiness_input: ExperimentReadinessInput,
    input_payload: bytes,
    decision_payload: bytes,
    evaluator_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": (
                EXPERIMENT_READINESS_PACKAGE_PROVENANCE_SCHEMA_V01
            ),
            "epoch_id": readiness_input.epoch_id,
            "compatibility_epoch": readiness_input.compatibility_epoch,
            "input_sha256": _sha256(input_payload),
            "decision_sha256": _sha256(decision_payload),
            "evaluator_sha256": _sha256(evaluator_payload),
            "evidence_count": len(readiness_input.artifacts),
        }
    )


def _source_payloads(
    readiness_input: ExperimentReadinessInput,
    artifact_sources: tuple[ExperimentReadinessArtifactSource, ...],
) -> dict[str, bytes]:
    if not isinstance(artifact_sources, tuple) or not all(
        isinstance(item, ExperimentReadinessArtifactSource)
        for item in artifact_sources
    ):
        raise ExperimentReadinessPackageError("artifact sources are invalid")
    by_id = {item.artifact_id: item for item in artifact_sources}
    expected = {item.artifact_id for item in readiness_input.artifacts}
    if len(by_id) != len(artifact_sources) or set(by_id) != expected:
        raise ExperimentReadinessPackageError(
            "artifact sources do not exactly match the readiness ledger"
        )
    payloads: dict[str, bytes] = {}
    for artifact in readiness_input.artifacts:
        payload = _regular_bytes(by_id[artifact.artifact_id].path, artifact.artifact_id)
        if _sha256(payload) != artifact.sha256:
            raise ExperimentReadinessPackageError(
                f"artifact digest disagrees for {artifact.artifact_id}"
            )
        payloads[f"evidence/{artifact.artifact_id}"] = payload
    return payloads


def materialize_experiment_readiness_package(
    *,
    readiness_input: ExperimentReadinessInput,
    artifact_sources: tuple[ExperimentReadinessArtifactSource, ...],
    evaluator_path: Path,
    destination: Path,
) -> ExperimentReadinessPackage:
    """Publish a manifest-last decision after hashing every cited source file."""

    if not isinstance(readiness_input, ExperimentReadinessInput):
        raise ExperimentReadinessPackageError("readiness input is invalid")
    output = Path(destination)
    partial = output.with_name(output.name + ".partial")
    if not output.is_absolute():
        raise ExperimentReadinessPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise ExperimentReadinessPackageError(
            "destination parent must be a real directory"
        )
    evaluator_payload = _regular_bytes(Path(evaluator_path), "evaluator")
    _bound_evaluator(evaluator_payload)
    evidence_payloads = _source_payloads(readiness_input, artifact_sources)
    input_payload = encode_experiment_readiness_input(readiness_input)
    decision = evaluate_experiment_readiness(readiness_input)
    decision_payload = encode_experiment_readiness_decision(decision)
    provenance_payload = _provenance(
        readiness_input=readiness_input,
        input_payload=input_payload,
        decision_payload=decision_payload,
        evaluator_payload=evaluator_payload,
    )
    payloads = {
        "experiment-readiness-input.json": input_payload,
        "experiment-readiness-decision.json": decision_payload,
        "experiment-readiness-provenance.json": provenance_payload,
        **evidence_payloads,
    }
    try:
        partial.mkdir(mode=0o700)
        (partial / "evidence").mkdir(mode=0o700)
        for name, payload in payloads.items():
            _write_once(partial / name, payload)
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        evidence_descriptor = os.open(
            partial / "evidence", os.O_RDONLY | os.O_DIRECTORY
        )
        try:
            os.fsync(evidence_descriptor)
        finally:
            os.close(evidence_descriptor)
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
    return ExperimentReadinessPackage(output, decision)


def verify_experiment_readiness_package(
    *,
    directory: Path,
    evaluator_path: Path,
) -> ExperimentReadinessPackage:
    """Re-hash preserved evidence and independently recompute the decision."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise ExperimentReadinessPackageError(
            "package root must be an absolute real directory"
        )
    if {item.name for item in root.iterdir()} != set(_ROOT_PAYLOADS) | {
        "SHA256SUMS",
        "evidence",
    }:
        raise ExperimentReadinessPackageError("package root file set is invalid")
    evidence_root = root / "evidence"
    if evidence_root.is_symlink() or not evidence_root.is_dir():
        raise ExperimentReadinessPackageError("evidence root is invalid")
    payloads = {name: _regular_bytes(root / name, name) for name in _ROOT_PAYLOADS}
    try:
        readiness_input = decode_experiment_readiness_input(
            payloads["experiment-readiness-input.json"]
        )
        observed_decision = decode_experiment_readiness_decision(
            payloads["experiment-readiness-decision.json"]
        )
    except (TypeError, ValueError) as exc:
        raise ExperimentReadinessPackageError(
            "readiness control artifact is invalid"
        ) from exc
    expected_names = {item.artifact_id for item in readiness_input.artifacts}
    if {item.name for item in evidence_root.iterdir()} != expected_names:
        raise ExperimentReadinessPackageError("evidence file set is invalid")
    for artifact in readiness_input.artifacts:
        name = f"evidence/{artifact.artifact_id}"
        payloads[name] = _regular_bytes(root / name, artifact.artifact_id)
        if _sha256(payloads[name]) != artifact.sha256:
            raise ExperimentReadinessPackageError(
                f"preserved evidence digest disagrees for {artifact.artifact_id}"
            )
    manifest = _regular_bytes(root / "SHA256SUMS", "SHA256SUMS")
    if manifest != _manifest(payloads):
        raise ExperimentReadinessPackageError("package checksum manifest disagrees")
    evaluator_payload = _regular_bytes(Path(evaluator_path), "evaluator")
    _bound_evaluator(evaluator_payload)
    expected_decision = evaluate_experiment_readiness(readiness_input)
    expected_decision_payload = encode_experiment_readiness_decision(
        expected_decision
    )
    expected_provenance = _provenance(
        readiness_input=readiness_input,
        input_payload=payloads["experiment-readiness-input.json"],
        decision_payload=expected_decision_payload,
        evaluator_payload=evaluator_payload,
    )
    if (
        observed_decision != expected_decision
        or payloads["experiment-readiness-decision.json"]
        != expected_decision_payload
        or payloads["experiment-readiness-provenance.json"]
        != expected_provenance
    ):
        raise ExperimentReadinessPackageError(
            "readiness decision or provenance disagrees with exact inputs"
        )
    return ExperimentReadinessPackage(root, observed_decision)

