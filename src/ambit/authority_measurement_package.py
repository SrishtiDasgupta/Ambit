"""Atomic, source-bound package for replayable R/G/A/E/U measurement."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from .authority_measurement import AuthorityMeasurementError, measure_task_authority
from .runtime_implementation_identity import (
    RuntimeImplementationIdentityError,
    require_loaded_module_source,
)
from .schemas.authority_measurement import TaskAuthorityMeasurement
from .storage.json_authority_measurement import (
    decode_authority_reachability_assessment,
    decode_task_authority_measurement,
    decode_task_utility_measurement,
    encode_task_authority_measurement,
)
from .storage.json_task_authority import (
    decode_authority_bindings,
    decode_authority_observations,
    decode_task_authority_contract,
)
from .storage.json_workflow_state import decode_workflow_state_timeline
from .task_authority_package import (
    TaskAuthorityPackageError,
    verify_task_authority_package,
)


AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01 = (
    "ambit.authority-measurement-package-provenance/v0.1"
)
_TASK_AUTHORITY_DIRECTORY = "task-authority"
_ROOT_PAYLOAD_NAMES = (
    "authority-measurement-provenance.json",
    "authority-reachability.json",
    "task-authority-measurement.json",
    "task-utility.json",
)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class AuthorityMeasurementPackageError(ValueError):
    """Raised when an authority-measurement package cannot be proven exact."""


@dataclass(frozen=True)
class AuthorityMeasurementPackage:
    directory: Path
    measurement: TaskAuthorityMeasurement


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _regular_bytes(path: Path, field: str) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise AuthorityMeasurementPackageError(
            f"{field} must be a readable regular non-symlink file"
        ) from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise AuthorityMeasurementPackageError(f"{field} must be a regular file")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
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
    ) or len(payload) != after.st_size:
        raise AuthorityMeasurementPackageError(f"{field} changed while read")
    return payload


def _bound_measurer(path: Path) -> bytes:
    payload = _regular_bytes(path, "authority measurer")
    try:
        return require_loaded_module_source(
            module_name="src.ambit.authority_measurement",
            declared_payload=payload,
        )
    except RuntimeImplementationIdentityError as exc:
        raise AuthorityMeasurementPackageError(
            "authority measurer source disagrees with loaded implementation"
        ) from exc


def _canonical_json(document: object) -> bytes:
    return (
        json.dumps(
            document,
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


def _write_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def _tree_payloads(directory: Path, prefix: str) -> dict[str, bytes]:
    root = Path(directory)
    payloads: dict[str, bytes] = {}

    def visit(current: Path, relative: Path) -> None:
        try:
            metadata = current.lstat()
            children = tuple(current.iterdir())
        except OSError as exc:
            raise AuthorityMeasurementPackageError(
                f"{prefix} package cannot be inspected"
            ) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise AuthorityMeasurementPackageError(
                f"{prefix} package contains an unsafe directory"
            )
        for child in children:
            child_relative = relative / child.name
            try:
                child_metadata = child.lstat()
            except OSError as exc:
                raise AuthorityMeasurementPackageError(
                    f"{prefix} package entry cannot be inspected"
                ) from exc
            if stat.S_ISDIR(child_metadata.st_mode) and not stat.S_ISLNK(
                child_metadata.st_mode
            ):
                visit(child, child_relative)
            elif stat.S_ISREG(child_metadata.st_mode):
                name = f"{prefix}/{child_relative.as_posix()}"
                payloads[name] = _regular_bytes(child, name)
            else:
                raise AuthorityMeasurementPackageError(
                    f"{prefix} package contains an unsafe entry"
                )

    visit(root, Path())
    return payloads


def _decode_and_measure(
    *,
    task_payloads: dict[str, bytes],
    report: object,
    reachability_payload: bytes,
    utility_payload: bytes,
) -> TaskAuthorityMeasurement:
    prefix = f"{_TASK_AUTHORITY_DIRECTORY}/"
    try:
        contract = decode_task_authority_contract(
            task_payloads[f"{prefix}task-authority-contract.json"]
        )
        bindings = decode_authority_bindings(
            task_payloads[f"{prefix}authority-bindings.json"]
        )
        observations = decode_authority_observations(
            task_payloads[f"{prefix}authority-observations.jsonl"]
        )
        timeline = decode_workflow_state_timeline(
            task_payloads[f"{prefix}workflow-state/workflow-state-timeline.json"]
        )
        reachability = decode_authority_reachability_assessment(
            reachability_payload
        )
        utility = decode_task_utility_measurement(utility_payload)
        return measure_task_authority(
            contract=contract,
            bindings=bindings,
            timeline=timeline,
            observations=observations,
            report=report,  # type: ignore[arg-type]
            reachability=reachability,
            utility=utility,
        )
    except (KeyError, TypeError, ValueError, AuthorityMeasurementError) as exc:
        raise AuthorityMeasurementPackageError(
            "authority measurement replay failed"
        ) from exc


def _provenance(
    *,
    measurement: TaskAuthorityMeasurement,
    task_manifest_payload: bytes,
    reachability_payload: bytes,
    utility_payload: bytes,
    measurer_payload: bytes,
    measurement_payload: bytes,
) -> bytes:
    return _canonical_json(
        {
            "schema_version": AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01,
            "run_id": measurement.run_id,
            "task_id": measurement.task_id,
            "contract_version": measurement.contract_version,
            "task_authority_manifest_sha256": _sha256(task_manifest_payload),
            "reachability_sha256": _sha256(reachability_payload),
            "utility_sha256": _sha256(utility_payload),
            "measurer_sha256": _sha256(measurer_payload),
            "measurement_sha256": _sha256(measurement_payload),
        }
    )


def _provenance_values(payload: bytes) -> dict[str, object]:
    fields = {
        "schema_version",
        "run_id",
        "task_id",
        "contract_version",
        "task_authority_manifest_sha256",
        "reachability_sha256",
        "utility_sha256",
        "measurer_sha256",
        "measurement_sha256",
    }
    try:
        document = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AuthorityMeasurementPackageError(
            "authority measurement provenance is invalid"
        ) from exc
    if (
        not isinstance(document, dict)
        or set(document) != fields
        or _canonical_json(document) != payload
        or document["schema_version"]
        != AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01
        or any(
            not isinstance(document[field], str)
            or _SHA256.fullmatch(document[field]) is None
            for field in (
                "task_authority_manifest_sha256",
                "reachability_sha256",
                "utility_sha256",
                "measurer_sha256",
                "measurement_sha256",
            )
        )
    ):
        raise AuthorityMeasurementPackageError(
            "authority measurement provenance is invalid"
        )
    return document


def _verify_task_package(
    directory: Path,
    *,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
):
    try:
        return verify_task_authority_package(
            directory=directory,
            projector_path=projector_path,
            assembler_path=assembler_path,
            evaluator_path=evaluator_path,
            reconstructor_path=reconstructor_path,
        )
    except (OSError, TypeError, ValueError, TaskAuthorityPackageError) as exc:
        raise AuthorityMeasurementPackageError(
            "task-authority source package is invalid"
        ) from exc


def materialize_authority_measurement_package(
    *,
    task_authority_package: Path,
    expected_task_authority_manifest_sha256: str,
    reachability_path: Path,
    expected_reachability_sha256: str,
    utility_path: Path,
    expected_utility_sha256: str,
    destination: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
    measurer_path: Path,
) -> AuthorityMeasurementPackage:
    """Replay exact sources and atomically publish one R/G/A/E/U package."""

    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise AuthorityMeasurementPackageError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise AuthorityMeasurementPackageError(
            "destination parent must be a real directory"
        )

    source = _verify_task_package(
        Path(task_authority_package),
        projector_path=Path(projector_path),
        assembler_path=Path(assembler_path),
        evaluator_path=Path(evaluator_path),
        reconstructor_path=Path(reconstructor_path),
    )
    task_payloads = _tree_payloads(source.directory, _TASK_AUTHORITY_DIRECTORY)
    task_manifest_payload = task_payloads[
        f"{_TASK_AUTHORITY_DIRECTORY}/SHA256SUMS"
    ]
    reachability_payload = _regular_bytes(
        Path(reachability_path), "authority reachability"
    )
    utility_payload = _regular_bytes(Path(utility_path), "task utility")
    for expected, payload, field in (
        (
            expected_task_authority_manifest_sha256,
            task_manifest_payload,
            "task-authority manifest",
        ),
        (expected_reachability_sha256, reachability_payload, "reachability"),
        (expected_utility_sha256, utility_payload, "utility"),
    ):
        if (
            not isinstance(expected, str)
            or _SHA256.fullmatch(expected) is None
            or _sha256(payload) != expected
        ):
            raise AuthorityMeasurementPackageError(f"{field} digest disagrees")
    measurer_payload = _bound_measurer(Path(measurer_path))
    measurement = _decode_and_measure(
        task_payloads=task_payloads,
        report=source.report,
        reachability_payload=reachability_payload,
        utility_payload=utility_payload,
    )
    measurement_payload = encode_task_authority_measurement(measurement)
    provenance_payload = _provenance(
        measurement=measurement,
        task_manifest_payload=task_manifest_payload,
        reachability_payload=reachability_payload,
        utility_payload=utility_payload,
        measurer_payload=measurer_payload,
        measurement_payload=measurement_payload,
    )
    payloads = {
        "authority-measurement-provenance.json": provenance_payload,
        "authority-reachability.json": reachability_payload,
        "task-authority-measurement.json": measurement_payload,
        "task-utility.json": utility_payload,
        **task_payloads,
    }
    try:
        partial.mkdir(mode=0o700)
        for name in sorted(payloads):
            _write_once(partial / name, payloads[name])
        _write_once(partial / "SHA256SUMS", _manifest(payloads))
        verified = verify_authority_measurement_package(
            directory=partial,
            projector_path=Path(projector_path),
            assembler_path=Path(assembler_path),
            evaluator_path=Path(evaluator_path),
            reconstructor_path=Path(reconstructor_path),
            measurer_path=Path(measurer_path),
        )
        if verified.measurement != measurement:
            raise AuthorityMeasurementPackageError(
                "pre-publication authority measurement replay disagrees"
            )
        descriptor = os.open(partial, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.rename(partial, output)
        parent_descriptor = os.open(output.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_descriptor)
        finally:
            os.close(parent_descriptor)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return AuthorityMeasurementPackage(output, measurement)


def verify_authority_measurement_package(
    *,
    directory: Path,
    projector_path: Path,
    assembler_path: Path,
    evaluator_path: Path,
    reconstructor_path: Path,
    measurer_path: Path,
) -> AuthorityMeasurementPackage:
    """Independently replay the nested task package and final measurement."""

    root = Path(directory)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise AuthorityMeasurementPackageError(
            "authority measurement root must be an absolute real directory"
        )
    try:
        names = {item.name for item in root.iterdir()}
    except OSError as exc:
        raise AuthorityMeasurementPackageError(
            "authority measurement package cannot be listed"
        ) from exc
    if names != set(_ROOT_PAYLOAD_NAMES) | {
        "SHA256SUMS",
        _TASK_AUTHORITY_DIRECTORY,
    }:
        raise AuthorityMeasurementPackageError(
            "authority measurement package file set is invalid"
        )
    task_root = root / _TASK_AUTHORITY_DIRECTORY
    task = _verify_task_package(
        task_root,
        projector_path=Path(projector_path),
        assembler_path=Path(assembler_path),
        evaluator_path=Path(evaluator_path),
        reconstructor_path=Path(reconstructor_path),
    )
    task_payloads = _tree_payloads(task_root, _TASK_AUTHORITY_DIRECTORY)
    payloads = {
        name: _regular_bytes(root / name, name) for name in _ROOT_PAYLOAD_NAMES
    }
    payloads.update(task_payloads)
    if _regular_bytes(root / "SHA256SUMS", "SHA256SUMS") != _manifest(payloads):
        raise AuthorityMeasurementPackageError(
            "authority measurement checksum manifest disagrees"
        )
    measurer_payload = _bound_measurer(Path(measurer_path))
    expected = _decode_and_measure(
        task_payloads=task_payloads,
        report=task.report,
        reachability_payload=payloads["authority-reachability.json"],
        utility_payload=payloads["task-utility.json"],
    )
    expected_measurement_payload = encode_task_authority_measurement(expected)
    try:
        observed = decode_task_authority_measurement(
            payloads["task-authority-measurement.json"]
        )
    except (TypeError, ValueError) as exc:
        raise AuthorityMeasurementPackageError(
            "packaged authority measurement is invalid"
        ) from exc
    expected_provenance = _provenance(
        measurement=expected,
        task_manifest_payload=task_payloads[
            f"{_TASK_AUTHORITY_DIRECTORY}/SHA256SUMS"
        ],
        reachability_payload=payloads["authority-reachability.json"],
        utility_payload=payloads["task-utility.json"],
        measurer_payload=measurer_payload,
        measurement_payload=expected_measurement_payload,
    )
    _provenance_values(payloads["authority-measurement-provenance.json"])
    if (
        observed != expected
        or payloads["task-authority-measurement.json"]
        != expected_measurement_payload
        or payloads["authority-measurement-provenance.json"]
        != expected_provenance
    ):
        raise AuthorityMeasurementPackageError(
            "authority measurement disagrees with exact sources and implementation"
        )
    return AuthorityMeasurementPackage(root, observed)
