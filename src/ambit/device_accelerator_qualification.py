"""Immutable qualification package for accelerator applicability captures."""

from __future__ import annotations

import enum
import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .device_accelerator_capture_run import (
    DeviceAcceleratorCaptureResult,
    DeviceAcceleratorCaptureRunError,
    verify_device_accelerator_capture,
)
from .schemas.device_accelerator import DeviceAcceleratorApplicability
from .schemas.sensor_bundle import SensorTerminalDisposition


DEVICE_ACCELERATOR_QUALIFICATION_RESULT_SCHEMA_V01 = (
    "ambit.device-accelerator-qualification-result/v0.1"
)
_SIMPLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class DeviceAcceleratorQualificationError(RuntimeError):
    """Raised when an applicability qualification package cannot be trusted."""


class DeviceAcceleratorQualificationProfile(str, enum.Enum):
    CPU_NOT_APPLICABLE = "cpu-not-applicable"
    GPU_ALLOCATED_VISIBLE = "gpu-allocated-visible"


@dataclass(frozen=True)
class DeviceAcceleratorQualificationResult:
    cell_id: str
    run_id: str
    profile: DeviceAcceleratorQualificationProfile
    job_id: int
    node_name: str
    source_capture_manifest_sha256: str
    snapshot_sha256: str
    outcome_sha256: str
    disposition: str
    failures: tuple[str, ...]
    schema_version: str = DEVICE_ACCELERATOR_QUALIFICATION_RESULT_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != DEVICE_ACCELERATOR_QUALIFICATION_RESULT_SCHEMA_V01:
            raise DeviceAcceleratorQualificationError(
                "unsupported qualification-result schema"
            )
        for value, field in (
            (self.cell_id, "cell_id"),
            (self.run_id, "run_id"),
            (self.node_name, "node_name"),
        ):
            if not isinstance(value, str) or _SIMPLE.fullmatch(value) is None:
                raise DeviceAcceleratorQualificationError(f"{field} is invalid")
        if not isinstance(self.profile, DeviceAcceleratorQualificationProfile):
            raise DeviceAcceleratorQualificationError("profile is invalid")
        if isinstance(self.job_id, bool) or not isinstance(self.job_id, int) or self.job_id < 1:
            raise DeviceAcceleratorQualificationError("job_id must be positive")
        for value, field in (
            (self.source_capture_manifest_sha256, "source capture manifest"),
            (self.snapshot_sha256, "snapshot"),
            (self.outcome_sha256, "outcome"),
        ):
            if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
                raise DeviceAcceleratorQualificationError(f"{field} digest is invalid")
        if self.disposition not in {"pass", "fail"}:
            raise DeviceAcceleratorQualificationError("disposition is invalid")
        if (
            not isinstance(self.failures, tuple)
            or any(
                not isinstance(item, str) or _SIMPLE.fullmatch(item) is None
                for item in self.failures
            )
            or self.failures != tuple(sorted(set(self.failures)))
            or (self.disposition == "pass") == bool(self.failures)
        ):
            raise DeviceAcceleratorQualificationError(
                "qualification failures disagree with disposition"
            )


@dataclass(frozen=True)
class DeviceAcceleratorQualificationPackage:
    directory: Path
    capture: DeviceAcceleratorCaptureResult
    qualification: DeviceAcceleratorQualificationResult


def _canonical(value: object) -> bytes:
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


def _encode(value: DeviceAcceleratorQualificationResult) -> bytes:
    return _canonical(
        {
            "schema_version": value.schema_version,
            "cell_id": value.cell_id,
            "run_id": value.run_id,
            "profile": value.profile.value,
            "job_id": value.job_id,
            "node_name": value.node_name,
            "source_capture_manifest_sha256": (
                value.source_capture_manifest_sha256
            ),
            "snapshot_sha256": value.snapshot_sha256,
            "outcome_sha256": value.outcome_sha256,
            "disposition": value.disposition,
            "failures": list(value.failures),
        }
    )


def _decode(payload: bytes) -> DeviceAcceleratorQualificationResult:
    fields = {
        "schema_version",
        "cell_id",
        "run_id",
        "profile",
        "job_id",
        "node_name",
        "source_capture_manifest_sha256",
        "snapshot_sha256",
        "outcome_sha256",
        "disposition",
        "failures",
    }
    try:
        root = json.loads(payload)
        if not isinstance(root, dict) or set(root) != fields:
            raise ValueError("fields")
        failures = root["failures"]
        if not isinstance(failures, list):
            raise ValueError("failures")
        result = DeviceAcceleratorQualificationResult(
            cell_id=root["cell_id"],
            run_id=root["run_id"],
            profile=DeviceAcceleratorQualificationProfile(root["profile"]),
            job_id=root["job_id"],
            node_name=root["node_name"],
            source_capture_manifest_sha256=root[
                "source_capture_manifest_sha256"
            ],
            snapshot_sha256=root["snapshot_sha256"],
            outcome_sha256=root["outcome_sha256"],
            disposition=root["disposition"],
            failures=tuple(failures),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        DeviceAcceleratorQualificationError,
    ) as exc:
        raise DeviceAcceleratorQualificationError(
            "qualification result is invalid"
        ) from exc
    if _encode(result) != payload:
        raise DeviceAcceleratorQualificationError(
            "qualification result is noncanonical"
        )
    return result


def _read(path: Path, label: str, *, allow_empty: bool = False) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise DeviceAcceleratorQualificationError(f"{label} is unsafe or missing")
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise DeviceAcceleratorQualificationError(f"cannot read {label}") from exc
    if not allow_empty and not payload:
        raise DeviceAcceleratorQualificationError(f"{label} is empty")
    return payload


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(
        path,
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0),
        0o600,
    )
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _source_payloads(root: Path) -> dict[str, bytes]:
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorQualificationError("source capture is unsafe")
    payloads: dict[str, bytes] = {}
    for path in root.rglob("*"):
        if path.is_symlink() or not path.is_file():
            raise DeviceAcceleratorQualificationError("source capture is unsafe")
        relative = path.relative_to(root).as_posix()
        payloads[relative] = _read(
            path,
            f"source capture {relative}",
            allow_empty=relative == "slurm-job.stderr",
        )
    return payloads


def _manifest(root: Path) -> bytes:
    entries = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.root"
    )
    return "".join(
        f"{hashlib.sha256(_read(path, path.name, allow_empty=path.name == 'slurm-job.stderr')).hexdigest()}  "
        f"./{path.relative_to(root).as_posix()}\n"
        for path in entries
    ).encode("ascii")


def _result(
    capture: DeviceAcceleratorCaptureResult,
    *,
    cell_id: str,
    profile: DeviceAcceleratorQualificationProfile,
    capture_root: Path,
) -> DeviceAcceleratorQualificationResult:
    expected = (
        capture.snapshot.applicability
        is DeviceAcceleratorApplicability.NOT_APPLICABLE
        and capture.outcome.disposition
        is SensorTerminalDisposition.NOT_APPLICABLE
        and not capture.snapshot.scheduler_gpu_allocations
        and not capture.snapshot.visible_devices
        if profile is DeviceAcceleratorQualificationProfile.CPU_NOT_APPLICABLE
        else capture.snapshot.applicability
        is DeviceAcceleratorApplicability.REQUIRED
        and capture.outcome.disposition is SensorTerminalDisposition.COLLECTED
        and bool(capture.snapshot.scheduler_gpu_allocations)
        and bool(capture.snapshot.visible_devices)
    )
    failures = () if expected else ("applicability-mismatch",)
    return DeviceAcceleratorQualificationResult(
        cell_id=cell_id,
        run_id=capture.snapshot.run_id,
        profile=profile,
        job_id=capture.snapshot.job_id,
        node_name=capture.snapshot.node_name,
        source_capture_manifest_sha256=hashlib.sha256(
            _read(capture_root / "SHA256SUMS", "source capture manifest")
        ).hexdigest(),
        snapshot_sha256=hashlib.sha256(
            _read(capture_root / "device-accelerator.json", "source snapshot")
        ).hexdigest(),
        outcome_sha256=hashlib.sha256(
            _read(capture_root / "device-channel-outcome.json", "source outcome")
        ).hexdigest(),
        disposition="pass" if not failures else "fail",
        failures=failures,
    )


def materialize_device_accelerator_qualification(
    *,
    source_capture: Path,
    destination: Path,
    cell_id: str,
    profile: DeviceAcceleratorQualificationProfile,
) -> DeviceAcceleratorQualificationPackage:
    """Copy one sealed capture and publish a derived qualification package."""

    source = Path(source_capture)
    try:
        capture = verify_device_accelerator_capture(source)
    except DeviceAcceleratorCaptureRunError as exc:
        raise DeviceAcceleratorQualificationError(
            "source capture is invalid or unsafe"
        ) from exc
    if not isinstance(profile, DeviceAcceleratorQualificationProfile):
        raise DeviceAcceleratorQualificationError("profile is invalid")
    qualification = _result(
        capture, cell_id=cell_id, profile=profile, capture_root=source
    )
    source_payloads = _source_payloads(source)
    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise DeviceAcceleratorQualificationError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise DeviceAcceleratorQualificationError(
            "destination parent must be a real directory"
        )
    try:
        partial.mkdir(mode=0o700)
        capture_destination = partial / "capture"
        capture_destination.mkdir(mode=0o700)
        for relative, payload in source_payloads.items():
            _write(capture_destination / relative, payload)
        _write(partial / "qualification-result.json", _encode(qualification))
        _write(partial / "SHA256SUMS.root", _manifest(partial))
        os.rename(partial, output)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return DeviceAcceleratorQualificationPackage(
        output,
        verify_device_accelerator_capture(output / "capture"),
        qualification,
    )


def verify_device_accelerator_qualification(
    directory: Path,
) -> DeviceAcceleratorQualificationPackage:
    """Independently replay one sealed accelerator qualification package."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorQualificationError(
            "qualification package must be a real directory"
        )
    if {path.name for path in root.iterdir()} != {
        "SHA256SUMS.root",
        "capture",
        "qualification-result.json",
    }:
        raise DeviceAcceleratorQualificationError(
            "qualification package entries disagree"
        )
    manifest = _read(root / "SHA256SUMS.root", "qualification manifest")
    if manifest != _manifest(root):
        raise DeviceAcceleratorQualificationError(
            "qualification manifest disagrees"
        )
    try:
        capture = verify_device_accelerator_capture(root / "capture")
        qualification = _decode(
            _read(root / "qualification-result.json", "qualification result")
        )
        expected = _result(
            capture,
            cell_id=qualification.cell_id,
            profile=qualification.profile,
            capture_root=root / "capture",
        )
    except (DeviceAcceleratorCaptureRunError, ValueError) as exc:
        raise DeviceAcceleratorQualificationError(
            "qualification payload is invalid"
        ) from exc
    if qualification != expected:
        raise DeviceAcceleratorQualificationError(
            "qualification result disagrees with source capture"
        )
    return DeviceAcceleratorQualificationPackage(root, capture, qualification)
