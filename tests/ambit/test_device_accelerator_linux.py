from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.device_accelerator_linux import (
    AcceleratorCandidateDisposition,
    AcceleratorDeviceCandidate,
    DeviceAcceleratorLinuxError,
    _drm_kernel_identity,
    classify_accelerator_candidate,
    derive_visible_accelerator_devices,
    observe_current_slurm_job_cgroup_path,
)
from src.ambit.schemas.device_accelerator import VisibleAcceleratorInterface


def test_current_process_cgroup_must_bind_the_declared_slurm_job(
    tmp_path: Path,
) -> None:
    cgroup_root = tmp_path / "cgroup"
    relative = Path(
        "system.slice/slurmstepd.scope/job_15001/step_batch/user/task_0"
    )
    target = cgroup_root / relative
    target.mkdir(parents=True)
    membership = tmp_path / "self.cgroup"
    membership.write_text(f"0::/{relative}\n", encoding="ascii")

    observed = observe_current_slurm_job_cgroup_path(
        job_id=15001,
        expected_cgroup_id=target.stat().st_ino,
        proc_self_cgroup=membership,
        cgroup_root=cgroup_root,
    )

    assert observed == f"/{relative}"


@pytest.mark.parametrize("job_id", [15002, 99999])
def test_current_process_cgroup_rejects_another_job(
    tmp_path: Path, job_id: int
) -> None:
    cgroup_root = tmp_path / "cgroup"
    relative = Path("slurm/job_15001/step_batch")
    target = cgroup_root / relative
    target.mkdir(parents=True)
    membership = tmp_path / "self.cgroup"
    membership.write_text(f"0::/{relative}\n", encoding="ascii")

    with pytest.raises(DeviceAcceleratorLinuxError, match="declared Slurm job"):
        observe_current_slurm_job_cgroup_path(
            job_id=job_id,
            expected_cgroup_id=target.stat().st_ino,
            proc_self_cgroup=membership,
            cgroup_root=cgroup_root,
        )


def test_current_process_cgroup_rejects_inode_disagreement(tmp_path: Path) -> None:
    cgroup_root = tmp_path / "cgroup"
    relative = Path("slurm/job_15001/step_batch")
    target = cgroup_root / relative
    target.mkdir(parents=True)
    membership = tmp_path / "self.cgroup"
    membership.write_text(f"0::/{relative}\n", encoding="ascii")

    with pytest.raises(DeviceAcceleratorLinuxError, match="identity disagree"):
        observe_current_slurm_job_cgroup_path(
            job_id=15001,
            expected_cgroup_id=target.stat().st_ino + 1,
            proc_self_cgroup=membership,
            cgroup_root=cgroup_root,
        )


def test_virtio_display_render_node_is_audited_but_not_an_accelerator() -> None:
    candidate = classify_accelerator_candidate(
        interface=VisibleAcceleratorInterface.DRM_RENDER,
        major=226,
        minor=128,
        driver="virtio-pci",
        pci_vendor_id="0x1af4",
        pci_device_id="0x1050",
    )

    assert candidate.disposition is AcceleratorCandidateDisposition.EXCLUDED
    assert candidate.reason_code == "virtio-display-device"
    assert derive_visible_accelerator_devices((candidate,)) == ()


def test_non_virtio_drm_render_node_remains_an_accelerator_candidate() -> None:
    candidate = classify_accelerator_candidate(
        interface=VisibleAcceleratorInterface.DRM_RENDER,
        major=226,
        minor=129,
        driver="amdgpu",
        pci_vendor_id="0x1002",
        pci_device_id="0x74a1",
    )

    assert candidate.disposition is AcceleratorCandidateDisposition.ACCELERATOR
    assert candidate.reason_code is None
    assert len(derive_visible_accelerator_devices((candidate,))) == 1


@pytest.mark.parametrize(
    ("driver", "vendor", "device"),
    [
        (None, "0x1af4", "0x1050"),
        ("virtio-pci", None, "0x1050"),
        ("virtio-pci", "0x1af4", None),
    ],
)
def test_drm_render_classification_requires_complete_kernel_identity(
    driver: str | None, vendor: str | None, device: str | None
) -> None:
    with pytest.raises(DeviceAcceleratorLinuxError, match="identity is incomplete"):
        classify_accelerator_candidate(
            interface=VisibleAcceleratorInterface.DRM_RENDER,
            major=226,
            minor=128,
            driver=driver,
            pci_vendor_id=vendor,
            pci_device_id=device,
        )


def test_candidate_evidence_rejects_false_exclusion() -> None:
    with pytest.raises(ValueError, match="classification"):
        AcceleratorDeviceCandidate(
            interface=VisibleAcceleratorInterface.DRM_RENDER,
            major=226,
            minor=128,
            driver="amdgpu",
            pci_vendor_id="0x1002",
            pci_device_id="0x74a1",
            disposition=AcceleratorCandidateDisposition.EXCLUDED,
            reason_code="virtio-display-device",
        )


def test_drm_identity_uses_the_verified_pci_ancestor(tmp_path: Path) -> None:
    sys_char = tmp_path / "char"
    buses = tmp_path / "bus"
    drivers = tmp_path / "drivers"
    pci = tmp_path / "devices" / "pci0000:00" / "0000:00:02.0"
    render = pci / "virtio1" / "drm" / "renderD128"
    render.mkdir(parents=True)
    sys_char.mkdir()
    (buses / "pci").mkdir(parents=True)
    (drivers / "virtio-pci").mkdir(parents=True)
    (pci / "vendor").write_text("0x1af4\n", encoding="ascii")
    (pci / "device").write_text("0x1050\n", encoding="ascii")
    (pci / "subsystem").symlink_to(buses / "pci")
    (pci / "driver").symlink_to(drivers / "virtio-pci")
    (render / "device").symlink_to(pci / "virtio1")
    (sys_char / "226:128").symlink_to(render)

    assert _drm_kernel_identity(
        major=226, minor=128, sys_dev_char_root=sys_char
    ) == ("virtio-pci", "0x1af4", "0x1050")
