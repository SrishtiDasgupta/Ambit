from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.ambit.production_slurm_step_bridge import (
    ProductionSlurmStepCoordinatorLease,
    ProductionSlurmStepBridgeError,
    ProductionSlurmStepHolder,
    decode_production_slurm_step_holder,
    encode_production_slurm_step_holder,
    leave_verified_production_slurm_step,
    join_verified_production_slurm_step,
    join_verified_production_slurm_step_for_cancellation,
)


class FakeSystem:
    def __init__(self, holder: ProductionSlurmStepHolder) -> None:
        self.holder = holder
        self.joined: tuple[str, int] | None = None
        self.joined_history: list[tuple[str, int]] = []

    def boot_id(self) -> str:
        return self.holder.boot_id

    def node_name(self) -> str:
        return self.holder.node_name

    def process_identity(self, pid: int) -> tuple[int, int, int, str]:
        if pid == self.holder.pid:
            return (
                self.holder.uid,
                self.holder.gid,
                self.holder.process_start_ticks,
                self.holder.cgroup_path,
            )
        if pid == 9001 and self.joined is not None:
            return (0, 0, 77, self.joined[0])
        return (0, 0, 77, "/system.slice")

    def current_pid(self) -> int:
        return 9001

    def join_cgroup(self, cgroup_path: str, pid: int) -> None:
        self.joined = (cgroup_path, pid)
        self.joined_history.append((cgroup_path, pid))


def holder() -> ProductionSlurmStepHolder:
    return ProductionSlurmStepHolder(
        run_id="production-seven-channel-20261015-003",
        job_id=14159,
        step_id="0",
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        pid=12345,
        process_start_ticks=45678,
        uid=os.getuid(),
        gid=os.getgid(),
        cgroup_path=(
            "/system.slice/slurmstepd.scope/job_14159/step_0/user/task_0"
        ),
    )


def test_step_holder_codec_is_canonical_and_exact() -> None:
    value = holder()
    payload = encode_production_slurm_step_holder(value)

    assert decode_production_slurm_step_holder(payload) == value
    with pytest.raises(ProductionSlurmStepBridgeError, match="invalid"):
        decode_production_slurm_step_holder(
            payload.replace(
                b"ambit.production-slurm-step-holder/v0.1",
                b"ambit.production-slurm-step-holder/v9.9",
            )
        )


def test_root_coordinator_joins_only_the_live_declared_step(tmp_path: Path) -> None:
    value = holder()
    ready = tmp_path / "step-ready.json"
    ready.write_bytes(encode_production_slurm_step_holder(value))
    ready.chmod(0o600)
    system = FakeSystem(value)

    result = join_verified_production_slurm_step(
        ready,
        expected_run_id=value.run_id,
        expected_job_id=value.job_id,
        expected_uid=value.uid,
        expected_gid=value.gid,
        expected_node_name=value.node_name,
        system=system,
        require_root=False,
    )

    assert result == value
    assert system.joined == (value.cgroup_path, 9001)


def test_cancellation_coordinator_returns_to_exact_source_cgroup(
    tmp_path: Path,
) -> None:
    value = holder()
    ready = tmp_path / "step-ready.json"
    ready.write_bytes(encode_production_slurm_step_holder(value))
    ready.chmod(0o600)
    system = FakeSystem(value)

    lease = join_verified_production_slurm_step_for_cancellation(
        ready,
        expected_run_id=value.run_id,
        expected_job_id=value.job_id,
        expected_uid=value.uid,
        expected_gid=value.gid,
        expected_node_name=value.node_name,
        system=system,
        require_root=False,
    )
    returned = leave_verified_production_slurm_step(
        lease,
        system=system,
        require_root=False,
    )

    assert isinstance(lease, ProductionSlurmStepCoordinatorLease)
    assert lease.holder == value
    assert lease.source_cgroup_path == "/system.slice"
    assert returned == lease
    assert system.joined_history == [
        (value.cgroup_path, 9001),
        ("/system.slice", 9001),
    ]


def test_cancellation_coordinator_cannot_leave_from_an_unexpected_cgroup(
    tmp_path: Path,
) -> None:
    value = holder()
    ready = tmp_path / "step-ready.json"
    ready.write_bytes(encode_production_slurm_step_holder(value))
    ready.chmod(0o600)
    system = FakeSystem(value)
    lease = join_verified_production_slurm_step_for_cancellation(
        ready,
        expected_run_id=value.run_id,
        expected_job_id=value.job_id,
        expected_uid=value.uid,
        expected_gid=value.gid,
        expected_node_name=value.node_name,
        system=system,
        require_root=False,
    )
    system.joined = ("/unexpected", 9001)

    with pytest.raises(
        ProductionSlurmStepBridgeError,
        match="coordinator left the verified step unexpectedly",
    ):
        leave_verified_production_slurm_step(
            lease,
            system=system,
            require_root=False,
        )

    assert system.joined_history == [(value.cgroup_path, 9001)]


def test_step_holder_substitution_fails_before_cgroup_join(tmp_path: Path) -> None:
    value = holder()
    ready = tmp_path / "step-ready.json"
    ready.write_bytes(encode_production_slurm_step_holder(value))
    ready.chmod(0o600)
    system = FakeSystem(value)

    with pytest.raises(
        ProductionSlurmStepBridgeError,
        match=(
            rf"job identity disagrees: expected run_id={value.run_id} "
            rf"job_id={value.job_id + 1}; observed run_id={value.run_id} "
            rf"job_id={value.job_id}"
        ),
    ):
        join_verified_production_slurm_step(
            ready,
            expected_run_id=value.run_id,
            expected_job_id=value.job_id + 1,
            expected_uid=value.uid,
            expected_gid=value.gid,
            expected_node_name=value.node_name,
            system=system,
            require_root=False,
        )
    assert system.joined is None


def test_live_holder_identity_must_match_ready_record(tmp_path: Path) -> None:
    value = holder()
    ready = tmp_path / "step-ready.json"
    ready.write_bytes(encode_production_slurm_step_holder(value))
    ready.chmod(0o600)
    system = FakeSystem(value)
    system.holder = ProductionSlurmStepHolder(
        **{**value.__dict__, "process_start_ticks": value.process_start_ticks + 1}
    )

    with pytest.raises(ProductionSlurmStepBridgeError, match="process identity"):
        join_verified_production_slurm_step(
            ready,
            expected_run_id=value.run_id,
            expected_job_id=value.job_id,
            expected_uid=value.uid,
            expected_gid=value.gid,
            expected_node_name=value.node_name,
            system=system,
            require_root=False,
        )
    assert system.joined is None
