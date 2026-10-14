"""Atomic trusted capture for resource-conditional accelerator applicability."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .credential_context_linux import observe_credential_subject_identity
from .device_accelerator_applicability import (
    build_device_accelerator_channel_outcome,
    derive_device_accelerator_snapshot,
)
from .device_accelerator_linux import (
    AcceleratorCandidateDisposition,
    AcceleratorDeviceCandidate,
    derive_visible_accelerator_devices,
)
from .schemas.credential_context import CredentialSubjectIdentity
from .schemas.device_accelerator import (
    DeviceAcceleratorSnapshot,
    VisibleAcceleratorDevice,
    VisibleAcceleratorInterface,
)
from .schemas.sensor_bundle import SensorChannelOutcome
from .storage.json_device_accelerator import (
    DeviceAcceleratorDecodeError,
    decode_device_accelerator_snapshot,
    encode_device_accelerator_snapshot,
)
from .storage.json_sensor_bundle import (
    SensorBundleDecodeError,
    decode_sensor_channel_outcome,
    encode_sensor_channel_outcome,
)


DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V01 = (
    "ambit.device-accelerator-capture-provenance/v0.1"
)
DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02 = (
    "ambit.device-accelerator-capture-provenance/v0.2"
)
DEVICE_ACCELERATOR_CANDIDATES_SCHEMA_V01 = (
    "ambit.device-accelerator-device-candidates/v0.1"
)
_PACKAGE_FILES_V01 = {
    "SHA256SUMS",
    "capture-provenance.json",
    "device-accelerator.json",
    "device-channel-outcome.json",
    "slurm-job.json",
    "slurm-job.stderr",
}
_PACKAGE_FILES_V02 = _PACKAGE_FILES_V01 | {"device-candidates.json"}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class DeviceAcceleratorCaptureRunError(RuntimeError):
    """Raised when accelerator applicability capture cannot be trusted."""


@dataclass(frozen=True)
class DeviceCommandResult:
    returncode: int
    stdout: bytes
    stderr: bytes

    def __post_init__(self) -> None:
        if isinstance(self.returncode, bool) or not isinstance(self.returncode, int):
            raise TypeError("returncode must be an integer")
        if not isinstance(self.stdout, bytes) or not isinstance(self.stderr, bytes):
            raise TypeError("command output must be bytes")


@dataclass(frozen=True)
class DeviceAcceleratorCaptureResult:
    directory: Path
    snapshot: DeviceAcceleratorSnapshot
    outcome: SensorChannelOutcome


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


def _stable_file(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    source = Path(path)
    if not source.is_absolute():
        raise DeviceAcceleratorCaptureRunError(f"{field} must be absolute")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(source, flags)
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise OSError("not regular")
        payload = b"".join(iter(lambda: os.read(descriptor, 1024 * 1024), b""))
        after = os.fstat(descriptor)
    except OSError as exc:
        raise DeviceAcceleratorCaptureRunError(
            f"{field} must be a readable regular file"
        ) from exc
    finally:
        if "descriptor" in locals():
            os.close(descriptor)
    if (
        (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
        != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        or (not allow_empty and not payload)
    ):
        raise DeviceAcceleratorCaptureRunError(f"{field} changed or is empty")
    return payload


def _read_package(path: Path, field: str, *, allow_empty: bool = False) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise DeviceAcceleratorCaptureRunError(
            f"{field} must be a regular non-symlink file"
        )
    try:
        payload = path.read_bytes()
    except OSError as exc:
        raise DeviceAcceleratorCaptureRunError(f"cannot read {field}") from exc
    if not allow_empty and not payload:
        raise DeviceAcceleratorCaptureRunError(f"{field} must not be empty")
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


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
        for name in sorted(payloads)
    ).encode("ascii")


def _encode_candidates(candidates: tuple[AcceleratorDeviceCandidate, ...]) -> bytes:
    if (
        not isinstance(candidates, tuple)
        or any(not isinstance(item, AcceleratorDeviceCandidate) for item in candidates)
        or candidates != tuple(sorted(set(candidates)))
    ):
        raise DeviceAcceleratorCaptureRunError(
            "device candidates must be ordered and unique"
        )
    return _canonical(
        {
            "schema_version": DEVICE_ACCELERATOR_CANDIDATES_SCHEMA_V01,
            "candidates": [
                {
                    "interface": item.interface.value,
                    "major": item.major,
                    "minor": item.minor,
                    "driver": item.driver,
                    "pci_vendor_id": item.pci_vendor_id,
                    "pci_device_id": item.pci_device_id,
                    "disposition": item.disposition.value,
                    "reason_code": item.reason_code,
                }
                for item in candidates
            ],
        }
    )


def _decode_candidates(payload: bytes) -> tuple[AcceleratorDeviceCandidate, ...]:
    try:
        raw = json.loads(payload)
        if (
            not isinstance(raw, dict)
            or set(raw) != {"schema_version", "candidates"}
            or raw["schema_version"] != DEVICE_ACCELERATOR_CANDIDATES_SCHEMA_V01
            or not isinstance(raw["candidates"], list)
        ):
            raise ValueError("candidate document")
        candidates = tuple(
            AcceleratorDeviceCandidate(
                interface=VisibleAcceleratorInterface(item["interface"]),
                major=item["major"],
                minor=item["minor"],
                driver=item["driver"],
                pci_vendor_id=item["pci_vendor_id"],
                pci_device_id=item["pci_device_id"],
                disposition=AcceleratorCandidateDisposition(item["disposition"]),
                reason_code=item["reason_code"],
            )
            for item in raw["candidates"]
            if isinstance(item, dict)
            and set(item)
            == {
                "interface",
                "major",
                "minor",
                "driver",
                "pci_vendor_id",
                "pci_device_id",
                "disposition",
                "reason_code",
            }
        )
        if len(candidates) != len(raw["candidates"]):
            raise ValueError("candidate entry")
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise DeviceAcceleratorCaptureRunError(
            "device candidate evidence is invalid"
        ) from exc
    if (
        candidates != tuple(sorted(set(candidates)))
        or _encode_candidates(candidates) != payload
    ):
        raise DeviceAcceleratorCaptureRunError("device candidate evidence is invalid")
    return candidates


def _default_runner(argv: tuple[str, ...], timeout_seconds: int) -> DeviceCommandResult:
    try:
        completed = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise DeviceAcceleratorCaptureRunError("scontrol timed out") from exc
    return DeviceCommandResult(completed.returncode, completed.stdout, completed.stderr)


def materialize_device_accelerator_capture(
    *,
    run_id: str,
    cluster_name: str,
    node_name: str,
    job_id: int,
    destination: Path,
    scontrol_path: Path,
    scontrol_sha256: str,
    command_runner: Callable[[tuple[str, ...], int], DeviceCommandResult] = _default_runner,
    subject_observer: Callable[[], CredentialSubjectIdentity] | None = None,
    cgroup_path_observer: Callable[[int, int], str] | None = None,
    device_observer: Callable[[], tuple[VisibleAcceleratorDevice, ...]] | None = None,
    candidate_observer: Callable[
        [], tuple[AcceleratorDeviceCandidate, ...]
    ]
    | None = None,
    utc_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    monotonic_ns: Callable[[], int] = time.monotonic_ns,
    timeout_seconds: int = 10,
) -> DeviceAcceleratorCaptureResult:
    """Collect, reconcile, and atomically seal one applicability snapshot."""

    executable = Path(scontrol_path)
    executable_payload = _stable_file(executable, "scontrol executable")
    observed_executable_sha = hashlib.sha256(executable_payload).hexdigest()
    if observed_executable_sha != scontrol_sha256:
        raise DeviceAcceleratorCaptureRunError("scontrol executable digest disagrees")
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or timeout_seconds < 1
    ):
        raise DeviceAcceleratorCaptureRunError("timeout_seconds must be positive")
    subject = (
        subject_observer()
        if subject_observer is not None
        else observe_credential_subject_identity(pid=os.getpid())
    )
    if not isinstance(subject, CredentialSubjectIdentity):
        raise DeviceAcceleratorCaptureRunError("subject observer returned invalid data")
    if device_observer is not None and candidate_observer is not None:
        raise DeviceAcceleratorCaptureRunError(
            "device and candidate observers are mutually exclusive"
        )
    if candidate_observer is not None:
        candidates = candidate_observer()
        devices = derive_visible_accelerator_devices(candidates)
    elif device_observer is None:
        from .device_accelerator_linux import observe_accelerator_device_candidates

        candidates = observe_accelerator_device_candidates()
        devices = derive_visible_accelerator_devices(candidates)
    else:
        devices = device_observer()
        if not isinstance(devices, tuple) or any(
            not isinstance(item, VisibleAcceleratorDevice) for item in devices
        ):
            raise DeviceAcceleratorCaptureRunError(
                "device observer returned invalid data"
            )
        if devices:
            raise DeviceAcceleratorCaptureRunError(
                "device observer cannot supply auditable candidate identity"
            )
        candidates = ()
    if cgroup_path_observer is None:
        from .device_accelerator_linux import observe_current_slurm_job_cgroup_path

        target_cgroup_path = observe_current_slurm_job_cgroup_path(
            job_id=job_id,
            expected_cgroup_id=subject.cgroup_id,
        )
    else:
        target_cgroup_path = cgroup_path_observer(job_id, subject.cgroup_id)
    argv = (str(executable), "--json", "show", "job", str(job_id))
    command = command_runner(argv, timeout_seconds)
    if command.returncode != 0:
        raise DeviceAcceleratorCaptureRunError(
            f"scontrol failed with status {command.returncode}"
        )
    snapshot = derive_device_accelerator_snapshot(
        raw_slurm_job=command.stdout,
        run_id=run_id,
        expected_cluster_name=cluster_name,
        expected_node_name=node_name,
        expected_job_id=job_id,
        target_cgroup_id=subject.cgroup_id,
        target_cgroup_path=target_cgroup_path,
        boot_id=subject.boot_id,
        visible_devices=devices,
        captured_at_utc=utc_clock(),
        captured_monotonic_ns=monotonic_ns(),
    )
    outcome = build_device_accelerator_channel_outcome(snapshot)
    candidate_payload = _encode_candidates(candidates)
    provenance = _canonical(
        {
            "schema_version": DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02,
            "command_argv": list(argv),
            "device_candidates_sha256": hashlib.sha256(candidate_payload).hexdigest(),
            "scontrol_sha256": observed_executable_sha,
            "slurm_stdout_sha256": hashlib.sha256(command.stdout).hexdigest(),
            "slurm_stderr_sha256": hashlib.sha256(command.stderr).hexdigest(),
            "subject_tgid": subject.tgid,
            "subject_process_start_ticks": subject.process_start_ticks,
        }
    )
    payloads = {
        "capture-provenance.json": provenance,
        "device-candidates.json": candidate_payload,
        "device-accelerator.json": encode_device_accelerator_snapshot(snapshot),
        "device-channel-outcome.json": encode_sensor_channel_outcome(outcome),
        "slurm-job.json": command.stdout,
        "slurm-job.stderr": command.stderr,
    }
    output = Path(destination)
    partial = output.with_name(f"{output.name}.partial")
    if not output.is_absolute():
        raise DeviceAcceleratorCaptureRunError("destination must be absolute")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if partial.exists() or partial.is_symlink():
        raise FileExistsError(partial)
    if output.parent.is_symlink() or not output.parent.is_dir():
        raise DeviceAcceleratorCaptureRunError(
            "destination parent must be a real directory"
        )
    try:
        partial.mkdir(mode=0o700)
        os.chmod(partial, 0o700)
        for name, payload in payloads.items():
            _write(partial / name, payload)
        _write(partial / "SHA256SUMS", _manifest(payloads))
        os.rename(partial, output)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    return DeviceAcceleratorCaptureResult(output, snapshot, outcome)


def verify_device_accelerator_capture(
    directory: Path,
) -> DeviceAcceleratorCaptureResult:
    """Independently replay one sealed accelerator applicability capture."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise DeviceAcceleratorCaptureRunError("capture must be a real directory")
    entries = tuple(root.iterdir())
    names = {path.name for path in entries}
    if (names != _PACKAGE_FILES_V01 and names != _PACKAGE_FILES_V02) or any(
        path.is_symlink() or not path.is_file() for path in entries
    ):
        raise DeviceAcceleratorCaptureRunError("capture package is incomplete or unsafe")
    payloads = {
        name: _read_package(
            root / name, name, allow_empty=name == "slurm-job.stderr"
        )
        for name in names
        if name != "SHA256SUMS"
    }
    if _read_package(root / "SHA256SUMS", "capture manifest") != _manifest(payloads):
        raise DeviceAcceleratorCaptureRunError("capture manifest disagrees")
    try:
        provenance = json.loads(payloads["capture-provenance.json"])
        schema = (
            provenance.get("schema_version")
            if isinstance(provenance, dict)
            else None
        )
        fields = {
            "schema_version",
            "command_argv",
            "scontrol_sha256",
            "slurm_stdout_sha256",
            "slurm_stderr_sha256",
            "subject_tgid",
            "subject_process_start_ticks",
        }
        if schema == DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02:
            fields.add("device_candidates_sha256")
        if (
            not isinstance(provenance, dict)
            or set(provenance) != fields
            or schema
            not in {
                DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V01,
                DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02,
            }
            or (
                schema == DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V01
                and names != _PACKAGE_FILES_V01
            )
            or (
                schema == DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02
                and names != _PACKAGE_FILES_V02
            )
            or _canonical(provenance) != payloads["capture-provenance.json"]
        ):
            raise ValueError("provenance")
        snapshot = decode_device_accelerator_snapshot(
            payloads["device-accelerator.json"]
        )
        candidates = (
            _decode_candidates(payloads["device-candidates.json"])
            if schema == DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02
            else None
        )
        command_argv = provenance["command_argv"]
        if (
            not isinstance(command_argv, list)
            or len(command_argv) != 5
            or any(not isinstance(item, str) for item in command_argv)
            or not command_argv[0].startswith("/")
            or command_argv[1:] != ["--json", "show", "job", str(snapshot.job_id)]
            or not isinstance(provenance["scontrol_sha256"], str)
            or _SHA256.fullmatch(provenance["scontrol_sha256"]) is None
            or isinstance(provenance["subject_tgid"], bool)
            or not isinstance(provenance["subject_tgid"], int)
            or provenance["subject_tgid"] < 1
            or isinstance(provenance["subject_process_start_ticks"], bool)
            or not isinstance(provenance["subject_process_start_ticks"], int)
            or provenance["subject_process_start_ticks"] < 1
            or provenance["slurm_stdout_sha256"]
            != hashlib.sha256(payloads["slurm-job.json"]).hexdigest()
            or provenance["slurm_stderr_sha256"]
            != hashlib.sha256(payloads["slurm-job.stderr"]).hexdigest()
            or (
                schema == DEVICE_ACCELERATOR_CAPTURE_PROVENANCE_SCHEMA_V02
                and provenance["device_candidates_sha256"]
                != hashlib.sha256(payloads["device-candidates.json"]).hexdigest()
            )
            or (
                candidates is not None
                and derive_visible_accelerator_devices(candidates)
                != snapshot.visible_devices
            )
        ):
            raise ValueError("provenance")
        outcome = decode_sensor_channel_outcome(
            payloads["device-channel-outcome.json"]
        )
        recomputed = derive_device_accelerator_snapshot(
            raw_slurm_job=payloads["slurm-job.json"],
            run_id=snapshot.run_id,
            expected_cluster_name=snapshot.cluster_name,
            expected_node_name=snapshot.node_name,
            expected_job_id=snapshot.job_id,
            target_cgroup_id=snapshot.target_cgroup_id,
            target_cgroup_path=snapshot.target_cgroup_path,
            boot_id=snapshot.boot_id,
            visible_devices=snapshot.visible_devices,
            captured_at_utc=snapshot.captured_at_utc,
            captured_monotonic_ns=snapshot.captured_monotonic_ns,
        )
    except (
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        DeviceAcceleratorDecodeError,
        SensorBundleDecodeError,
    ) as exc:
        raise DeviceAcceleratorCaptureRunError("capture payload is invalid") from exc
    if (
        recomputed != snapshot
        or outcome != build_device_accelerator_channel_outcome(snapshot)
    ):
        raise DeviceAcceleratorCaptureRunError("capture source binding disagrees")
    return DeviceAcceleratorCaptureResult(root, snapshot, outcome)
