from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.device_accelerator_linux import (
    DeviceAcceleratorLinuxError,
    observe_current_slurm_job_cgroup_path,
)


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
