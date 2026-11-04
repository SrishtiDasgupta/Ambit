from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.device_accelerator_capture_run import DeviceCommandResult
from src.ambit.production_snapshot_capture_linux import (
    ProductionSnapshotCaptureConfiguration,
    ProductionSnapshotCaptureLinuxError,
    capture_production_snapshot_activations,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.schemas.credential_context import derive_process_lifetime_identity
from src.ambit.storage.json_credential_context_configuration import (
    encode_credential_classification_manifest,
)
from tests.ambit.test_production_snapshot_precondition import (
    classification,
    credential_proc,
    credential_subject,
    device_source,
)
from tests.ambit.test_production_workload_release_coordinator import ready


def executable(path: Path, payload: bytes) -> Path:
    path.write_bytes(payload)
    path.chmod(0o700)
    return path


def configuration(tmp_path: Path) -> ProductionSnapshotCaptureConfiguration:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    controls = root / "controls"
    controls.mkdir()
    classification_path = controls / "credential-classification.json"
    classification_path.write_bytes(
        encode_credential_classification_manifest(classification())
    )
    scontrol = executable(tmp_path / "scontrol", b"scontrol\n")
    return ProductionSnapshotCaptureConfiguration(
        coordination_root=root,
        credential_capture_relative_path="captures/credential-context",
        credential_classification_relative_path=(
            "controls/credential-classification.json"
        ),
        credential_configuration_relative_path=(
            "controls/credential/configuration.json"
        ),
        credential_implementation_relative_path=(
            "controls/credential/implementation.json"
        ),
        device_capture_relative_path="captures/device-accelerator",
        device_configuration_relative_path="controls/device/configuration.json",
        device_implementation_relative_path="controls/device/implementation.json",
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        credential_proc_root=credential_proc(tmp_path),
        device_timeout_seconds=10,
    )


def command_runner(
    argv: tuple[str, ...], timeout_seconds: int
) -> DeviceCommandResult:
    assert argv[-1] == str(ready().subject.job_id)
    assert timeout_seconds == 10
    return DeviceCommandResult(0, device_source(), b"")


def test_captures_and_replays_both_snapshots_for_exact_ready_subject(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)

    activations = capture_production_snapshot_activations(
        configuration=configured,
        ready=ready(),
        subject_observer=lambda subject: credential_subject(),
        command_runner=command_runner,
        cgroup_path_observer=lambda job_id, cgroup_id: ready().subject.cgroup_path,
        candidate_observer=lambda: (),
    )

    assert activations.credential.channel is SensorChannel.CREDENTIAL_CONTEXT
    assert activations.device.channel is SensorChannel.DEVICE_ACCELERATOR
    assert activations.credential.capture_relative_path == (
        "captures/credential-context"
    )
    assert activations.device.capture_relative_path == "captures/device-accelerator"
    assert configured.coordination_root.joinpath(
        activations.credential.capture_relative_path,
        "SHA256SUMS",
    ).is_file()
    assert configured.coordination_root.joinpath(
        activations.device.capture_relative_path,
        "SHA256SUMS",
    ).is_file()


def test_device_snapshot_uses_root_observed_ready_subject_cgroup(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)

    activations = capture_production_snapshot_activations(
        configuration=configured,
        ready=ready(),
        subject_observer=lambda subject: credential_subject(),
        command_runner=command_runner,
        candidate_observer=lambda: (),
    )

    assert activations.device.channel is SensorChannel.DEVICE_ACCELERATOR
    assert configured.coordination_root.joinpath(
        "captures/device-accelerator/device-accelerator.json"
    ).is_file()


def test_rejects_reobserved_subject_disagreement_before_capture(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    wrong = replace(credential_subject(), cgroup_id=ready().subject.cgroup_id + 1)

    with pytest.raises(
        ProductionSnapshotCaptureLinuxError,
        match="subject disagrees",
    ):
        capture_production_snapshot_activations(
            configuration=configured,
            ready=ready(),
            subject_observer=lambda subject: wrong,
            command_runner=command_runner,
            cgroup_path_observer=lambda job_id, cgroup_id: ready().subject.cgroup_path,
            candidate_observer=lambda: (),
        )
    assert not configured.coordination_root.joinpath("captures").exists()


def test_rejects_subject_lifetime_change_after_capture_and_retains_evidence(
    tmp_path: Path,
) -> None:
    configured = configuration(tmp_path)
    calls = 0

    def observer(subject):
        nonlocal calls
        calls += 1
        if calls == 1:
            return credential_subject()
        original = credential_subject()
        changed_ticks = original.process_start_ticks + 1
        return replace(
            original,
            process_start_ticks=changed_ticks,
            process_lifetime_identity=derive_process_lifetime_identity(
                boot_id=original.boot_id,
                tgid=original.tgid,
                process_start_ticks=changed_ticks,
            ),
        )

    with pytest.raises(
        ProductionSnapshotCaptureLinuxError,
        match="changed during snapshot capture",
    ):
        capture_production_snapshot_activations(
            configuration=configured,
            ready=ready(),
            subject_observer=observer,
            command_runner=command_runner,
            cgroup_path_observer=lambda job_id, cgroup_id: ready().subject.cgroup_path,
            candidate_observer=lambda: (),
        )
    assert configured.coordination_root.joinpath(
        "captures/credential-context/SHA256SUMS"
    ).is_file()
    assert configured.coordination_root.joinpath(
        "captures/device-accelerator/SHA256SUMS"
    ).is_file()


def test_device_failure_retains_sealed_credential_capture(tmp_path: Path) -> None:
    configured = configuration(tmp_path)

    with pytest.raises(
        ProductionSnapshotCaptureLinuxError,
        match="device snapshot capture failed",
    ):
        capture_production_snapshot_activations(
            configuration=configured,
            ready=ready(),
            subject_observer=lambda subject: credential_subject(),
            command_runner=lambda argv, timeout: DeviceCommandResult(1, b"", b"bad"),
            cgroup_path_observer=lambda job_id, cgroup_id: ready().subject.cgroup_path,
            candidate_observer=lambda: (),
        )
    assert configured.coordination_root.joinpath(
        "captures/credential-context/SHA256SUMS"
    ).is_file()
    assert not configured.coordination_root.joinpath(
        "captures/device-accelerator"
    ).exists()
