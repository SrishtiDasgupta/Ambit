from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.device_accelerator_capture_run import (
    DeviceAcceleratorCaptureRunError,
    DeviceCommandResult,
    materialize_device_accelerator_capture,
    verify_device_accelerator_capture,
)
from src.ambit.device_accelerator_linux import (
    AcceleratorCandidateDisposition,
    AcceleratorDeviceCandidate,
)
from src.ambit.schemas.credential_context import (
    CredentialSubjectIdentity,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.device_accelerator import (
    DeviceAcceleratorApplicability,
    VisibleAcceleratorInterface,
)
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from tests.ambit.test_device_accelerator_applicability import source


NOW = datetime(2026, 10, 14, 12, tzinfo=timezone.utc)


def _reseal(directory: Path) -> None:
    names = sorted(path.name for path in directory.iterdir() if path.name != "SHA256SUMS")
    (directory / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256((directory / name).read_bytes()).hexdigest()}  {name}\n"
            for name in names
        ),
        encoding="ascii",
    )


def subject() -> CredentialSubjectIdentity:
    boot = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"
    return CredentialSubjectIdentity(
        boot_id=boot,
        tgid=1234,
        process_start_ticks=5678,
        cgroup_id=90210,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot, tgid=1234, process_start_ticks=5678
        ),
    )


def test_materializes_and_independently_replays_cpu_applicability(
    tmp_path: Path,
) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    destination = tmp_path / "capture"

    result = materialize_device_accelerator_capture(
        run_id="run-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        destination=destination,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        subject_observer=subject,
        cgroup_path_observer=lambda job_id, cgroup_id: (
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        candidate_observer=lambda: (
            AcceleratorDeviceCandidate(
                interface=VisibleAcceleratorInterface.DRM_RENDER,
                major=226,
                minor=128,
                driver="virtio-pci",
                pci_vendor_id="0x1af4",
                pci_device_id="0x1050",
                disposition=AcceleratorCandidateDisposition.EXCLUDED,
                reason_code="virtio-display-device",
            ),
        ),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    replayed = verify_device_accelerator_capture(destination)

    assert replayed.snapshot == result.snapshot
    assert replayed.snapshot.applicability is (
        DeviceAcceleratorApplicability.NOT_APPLICABLE
    )
    assert replayed.outcome.disposition is SensorTerminalDisposition.NOT_APPLICABLE
    assert {path.name for path in destination.iterdir()} == {
        "SHA256SUMS",
        "capture-provenance.json",
        "device-candidates.json",
        "device-accelerator.json",
        "device-channel-outcome.json",
        "slurm-job.json",
        "slurm-job.stderr",
    }
    candidates = json.loads((destination / "device-candidates.json").read_bytes())
    assert candidates["candidates"][0]["reason_code"] == "virtio-display-device"


def test_capture_rejects_command_failure_and_source_tampering(tmp_path: Path) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    digest = hashlib.sha256(scontrol.read_bytes()).hexdigest()
    common = dict(
        run_id="run-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        scontrol_path=scontrol,
        scontrol_sha256=digest,
        subject_observer=subject,
        cgroup_path_observer=lambda job_id, cgroup_id: (
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    with pytest.raises(DeviceAcceleratorCaptureRunError, match="scontrol failed"):
        materialize_device_accelerator_capture(
            destination=tmp_path / "failed",
            command_runner=lambda argv, timeout: DeviceCommandResult(1, b"", b"bad"),
            **common,
        )

    destination = tmp_path / "capture"
    materialize_device_accelerator_capture(
        destination=destination,
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        **common,
    )
    (destination / "slurm-job.json").write_bytes(b"{}\n")
    with pytest.raises(DeviceAcceleratorCaptureRunError):
        verify_device_accelerator_capture(destination)


def test_capture_rejects_executable_substitution(tmp_path: Path) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    with pytest.raises(DeviceAcceleratorCaptureRunError, match="digest"):
        materialize_device_accelerator_capture(
            run_id="run-001",
            cluster_name="white-lion",
            node_name="white-lion-node3",
            job_id=15001,
            destination=tmp_path / "capture",
            scontrol_path=scontrol,
            scontrol_sha256="0" * 64,
            command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
            subject_observer=subject,
            cgroup_path_observer=lambda job_id, cgroup_id: (
                "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
            ),
            device_observer=lambda: (),
            utc_clock=lambda: NOW,
            monotonic_ns=lambda: 123,
        )


def test_replay_rejects_manifest_consistent_provenance_substitution(
    tmp_path: Path,
) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    destination = tmp_path / "capture"
    materialize_device_accelerator_capture(
        run_id="run-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        destination=destination,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        subject_observer=subject,
        cgroup_path_observer=lambda job_id, cgroup_id: (
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    provenance_path = destination / "capture-provenance.json"
    provenance = json.loads(provenance_path.read_bytes())
    provenance["command_argv"][-1] = "99999"
    provenance_path.write_bytes(
        (json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    payload_names = sorted(
        path.name for path in destination.iterdir() if path.name != "SHA256SUMS"
    )
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256((destination / name).read_bytes()).hexdigest()}  {name}\n"
            for name in payload_names
        ),
        encoding="ascii",
    )

    with pytest.raises(DeviceAcceleratorCaptureRunError, match="payload is invalid"):
        verify_device_accelerator_capture(destination)


def test_replay_rejects_manifest_consistent_candidate_reclassification(
    tmp_path: Path,
) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    destination = tmp_path / "capture"
    materialize_device_accelerator_capture(
        run_id="run-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        destination=destination,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        subject_observer=subject,
        cgroup_path_observer=lambda job_id, cgroup_id: (
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        candidate_observer=lambda: (
            AcceleratorDeviceCandidate(
                interface=VisibleAcceleratorInterface.DRM_RENDER,
                major=226,
                minor=128,
                driver="virtio-pci",
                pci_vendor_id="0x1af4",
                pci_device_id="0x1050",
                disposition=AcceleratorCandidateDisposition.EXCLUDED,
                reason_code="virtio-display-device",
            ),
        ),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    path = destination / "device-candidates.json"
    document = json.loads(path.read_bytes())
    document["candidates"][0]["disposition"] = "accelerator"
    document["candidates"][0]["reason_code"] = None
    path.write_bytes(
        (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    provenance_path = destination / "capture-provenance.json"
    provenance = json.loads(provenance_path.read_bytes())
    provenance["device_candidates_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    provenance_path.write_bytes(
        (json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    _reseal(destination)

    with pytest.raises(DeviceAcceleratorCaptureRunError, match="candidate evidence"):
        verify_device_accelerator_capture(destination)


def test_replay_remains_compatible_with_v01_capture_packages(tmp_path: Path) -> None:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    destination = tmp_path / "capture"
    materialize_device_accelerator_capture(
        run_id="run-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        destination=destination,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        subject_observer=subject,
        cgroup_path_observer=lambda job_id, cgroup_id: (
            "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
        ),
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    (destination / "device-candidates.json").unlink()
    provenance_path = destination / "capture-provenance.json"
    provenance = json.loads(provenance_path.read_bytes())
    provenance["schema_version"] = "ambit.device-accelerator-capture-provenance/v0.1"
    del provenance["device_candidates_sha256"]
    provenance_path.write_bytes(
        (json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )
    _reseal(destination)

    replayed = verify_device_accelerator_capture(destination)
    assert replayed.snapshot.applicability is DeviceAcceleratorApplicability.NOT_APPLICABLE
