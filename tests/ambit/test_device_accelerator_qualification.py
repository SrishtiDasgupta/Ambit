from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.device_accelerator_capture_run import (
    DeviceCommandResult,
    materialize_device_accelerator_capture,
)
from src.ambit.device_accelerator_qualification import (
    DeviceAcceleratorQualificationError,
    DeviceAcceleratorQualificationProfile,
    materialize_device_accelerator_qualification,
    verify_device_accelerator_qualification,
)
from src.ambit.schemas.credential_context import (
    CredentialSubjectIdentity,
    derive_process_lifetime_identity,
)
from tests.ambit.test_device_accelerator_applicability import source


NOW = datetime(2026, 10, 14, 15, tzinfo=timezone.utc)
CGROUP = "/system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"


def _subject() -> CredentialSubjectIdentity:
    boot = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"
    return CredentialSubjectIdentity(
        boot_id=boot,
        tgid=1234,
        process_start_ticks=5678,
        cgroup_id=90210,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=boot,
            tgid=1234,
            process_start_ticks=5678,
        ),
    )


def _capture(tmp_path: Path) -> Path:
    scontrol = tmp_path / "scontrol"
    scontrol.write_bytes(b"trusted-scontrol\n")
    destination = tmp_path / "capture"
    materialize_device_accelerator_capture(
        run_id="device-qualification-001",
        cluster_name="white-lion",
        node_name="white-lion-node3",
        job_id=15001,
        destination=destination,
        scontrol_path=scontrol,
        scontrol_sha256=hashlib.sha256(scontrol.read_bytes()).hexdigest(),
        command_runner=lambda argv, timeout: DeviceCommandResult(0, source(), b""),
        subject_observer=_subject,
        cgroup_path_observer=lambda job_id, cgroup_id: CGROUP,
        device_observer=lambda: (),
        utc_clock=lambda: NOW,
        monotonic_ns=lambda: 123,
    )
    return destination


def test_materializes_and_replays_cpu_qualification(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    result = materialize_device_accelerator_qualification(
        source_capture=capture,
        destination=tmp_path / "qualification",
        cell_id="cpu-not-applicable-r1",
        profile=DeviceAcceleratorQualificationProfile.CPU_NOT_APPLICABLE,
    )
    replayed = verify_device_accelerator_qualification(result.directory)

    assert result.qualification.disposition == "pass"
    assert result.qualification.failures == ()
    assert replayed == result
    assert (result.directory / "capture" / "SHA256SUMS").read_bytes() == (
        capture / "SHA256SUMS"
    ).read_bytes()
    assert all(
        "  ./" in line
        for line in (result.directory / "SHA256SUMS.root")
        .read_text(encoding="ascii")
        .splitlines()
    )


def test_profile_disagreement_is_sealed_as_failure(tmp_path: Path) -> None:
    result = materialize_device_accelerator_qualification(
        source_capture=_capture(tmp_path),
        destination=tmp_path / "qualification",
        cell_id="gpu-required-r1",
        profile=DeviceAcceleratorQualificationProfile.GPU_ALLOCATED_VISIBLE,
    )

    assert result.qualification.disposition == "fail"
    assert result.qualification.failures == ("applicability-mismatch",)
    assert verify_device_accelerator_qualification(result.directory) == result


def test_replay_rejects_manifest_consistent_result_substitution(
    tmp_path: Path,
) -> None:
    result = materialize_device_accelerator_qualification(
        source_capture=_capture(tmp_path),
        destination=tmp_path / "qualification",
        cell_id="cpu-not-applicable-r1",
        profile=DeviceAcceleratorQualificationProfile.CPU_NOT_APPLICABLE,
    )
    result_path = result.directory / "qualification-result.json"
    payload = result_path.read_bytes().replace(b'"pass"', b'"fail"')
    result_path.write_bytes(payload)
    entries = sorted(
        path
        for path in result.directory.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS.root"
    )
    (result.directory / "SHA256SUMS.root").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
            f"{path.relative_to(result.directory).as_posix()}\n"
            for path in entries
        ),
        encoding="ascii",
    )

    with pytest.raises(DeviceAcceleratorQualificationError):
        verify_device_accelerator_qualification(result.directory)


def test_materializer_rejects_source_symlinks(tmp_path: Path) -> None:
    capture = _capture(tmp_path)
    (capture / "unsafe").symlink_to(capture / "SHA256SUMS")
    with pytest.raises(DeviceAcceleratorQualificationError, match="unsafe"):
        materialize_device_accelerator_qualification(
            source_capture=capture,
            destination=tmp_path / "qualification",
            cell_id="cpu-not-applicable-r1",
            profile=DeviceAcceleratorQualificationProfile.CPU_NOT_APPLICABLE,
        )
