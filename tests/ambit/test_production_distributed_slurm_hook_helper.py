from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_network_scope import (
    admit_production_distributed_network_scope,
)
from src.ambit.production_distributed_slurm_hook_helper import (
    ProductionDistributedSlurmHookHelperError,
    await_production_slurm_post_fork_records,
    await_production_slurm_task_authorization,
    load_production_slurm_allocation_authorization,
    load_production_slurm_hook_plan,
    load_production_slurm_node_launch_configuration,
    load_production_slurm_node_capture_failure,
    load_production_slurm_task_subject,
    prepare_production_slurm_hook_spool,
    probe_production_slurm_hook_admission,
    production_slurm_hook_spool,
    publish_production_slurm_allocation_authorization,
    publish_production_slurm_activation_subject,
    publish_production_slurm_rank_subject,
    publish_production_slurm_post_fork,
)
from src.ambit.production_distributed_slurm_launch import (
    authorize_production_distributed_slurm_tasks,
)
from src.ambit.production_distributed_slurm_launch_linux import (
    ProductionDistributedSlurmLaunchLinuxError,
    resolve_production_slurm_task_step_cgroup,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionDistributedLaunchAuthorization,
    ProductionNodeCaptureFailure,
)
from src.ambit.schemas.production_distributed_launch_configuration import (
    ProductionDistributedLaunchNodeConfiguration,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    encode_production_distributed_capture_plan,
    encode_production_distributed_capture_record,
    production_distributed_capture_sha256,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)
from src.ambit.storage.json_production_distributed_network_scope import (
    decode_production_distributed_network_scope_record,
    encode_production_distributed_network_scope_record,
)
from src.ambit.storage.json_production_distributed_slurm_launch import (
    write_production_distributed_slurm_launch_record,
)
from src.ambit.storage.json_production_distributed_launch_configuration import (
    write_production_distributed_launch_node_configuration,
)


NOW = datetime(2026, 10, 27, 20, 0, tzinfo=timezone.utc)
NODE = "white-lion-node3"
BOOT = "11111111-1111-4111-8111-111111111111"


def _plan() -> ProductionDistributedCapturePlan:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    return ProductionDistributedCapturePlan(
        run_id="hook-helper-001", nonce="a" * 64,
        cluster_name="white-lion", job_id=14242, expected_nodes=(NODE,),
        release_sha256="b" * 64, compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel, scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )


def _spool(tmp_path: Path) -> tuple[Path, Path, Path, int]:
    uid = os.getuid()
    root = tmp_path / "spool"
    step = root / "job_14242/step_0"
    directories = (
        root, step.parent, step,
        step / "registrations", step / "forks", step / "subjects",
        step / "authorizations", step / "launch-gate-timings",
    )
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
    for directory in directories:
        directory.chmod(0o700)
    plan = _plan()
    write_production_distributed_capture_plan(step / "plan.json", plan)
    proc_root = tmp_path / "proc"
    (proc_root / "700").mkdir(parents=True)
    (proc_root / "700/cgroup").write_text(
        "0::/slurm/job_14242/step_0\n", encoding="ascii"
    )
    cgroup_root = tmp_path / "cgroup"
    cgroup = cgroup_root / "slurm/job_14242/step_0"
    cgroup.mkdir(parents=True)
    return root, proc_root, cgroup_root, uid


def _subject(cgroup_id: int) -> ProductionRuntimeSubject:
    return ProductionRuntimeSubject(
        run_id="hook-helper-001", cluster_name="white-lion", job_id=14242,
        step_id="14242.0", node_name=NODE, boot_id=BOOT, pid=700, tgid=700,
        process_start_ticks=902, cgroup_path="/slurm/job_14242/step_0",
        cgroup_id=cgroup_id, executable_sha256="e" * 64,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT, tgid=700, process_start_ticks=902,
        ),
    )


def _node_configuration() -> ProductionDistributedLaunchNodeConfiguration:
    return ProductionDistributedLaunchNodeConfiguration(
        run_id="hook-helper-001", job_id=14242, step_number=0,
        node_name=NODE, coordinator_address="10.0.0.1",
        coordinator_port=49491,
        coordinator_server_hostname="ambit-coordinator",
        certificate="/etc/ambit/node.pem", certificate_sha256="1" * 64,
        private_key="/etc/ambit/node.key", private_key_sha256="2" * 64,
        certificate_authority="/etc/ambit/ca.pem",
        certificate_authority_sha256="3" * 64,
        coordinator_certificate="/etc/ambit/coordinator.pem",
        coordinator_certificate_sha256="4" * 64,
        transport_implementation="/opt/ambit/launch.pyz",
        transport_implementation_sha256="5" * 64,
        readiness_timeout_seconds=30,
        authorization_timeout_seconds=60,
    )


def test_prepares_one_write_once_plan_bound_spool(tmp_path: Path) -> None:
    uid = os.getuid()
    root = tmp_path / "spool"
    root.mkdir(mode=0o700)
    plan = _plan()
    source = tmp_path / "plan.json"
    write_production_distributed_capture_plan(source, plan)
    digest = hashlib.sha256(
        encode_production_distributed_capture_plan(plan)
    ).hexdigest()

    spool, observed_digest = prepare_production_slurm_hook_spool(
        coordination_root=root,
        job_id=plan.job_id,
        step_number=0,
        plan_path=source,
        plan_sha256=digest,
        effective_uid=0,
        trusted_uid=uid,
    )

    assert observed_digest == digest
    assert spool.step == root / "job_14242/step_0"
    assert (spool.step / "plan.json").read_bytes() == source.read_bytes()
    assert (spool.step / "plan.json").stat().st_mode & 0o777 == 0o400
    for directory in (
        spool.registrations, spool.forks, spool.subjects,
        spool.authorizations,
    ):
        assert directory.is_dir()
        assert directory.stat().st_mode & 0o777 == 0o700

    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="write-once spool publication failed",
    ):
        prepare_production_slurm_hook_spool(
            coordination_root=root,
            job_id=plan.job_id,
            step_number=0,
            plan_path=source,
            plan_sha256=digest,
            effective_uid=0,
            trusted_uid=uid,
        )


def test_spool_preparation_rejects_untrusted_or_changed_plan(
    tmp_path: Path,
) -> None:
    root = tmp_path / "spool"
    root.mkdir(mode=0o700)
    source = tmp_path / "plan.json"
    write_production_distributed_capture_plan(source, _plan())
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="trusted root boundary",
    ):
        prepare_production_slurm_hook_spool(
            coordination_root=root,
            job_id=14242,
            step_number=0,
            plan_path=source,
            plan_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
            effective_uid=1000,
            trusted_uid=os.getuid(),
        )
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="plan digest disagrees",
    ):
        prepare_production_slurm_hook_spool(
            coordination_root=root,
            job_id=14242,
            step_number=0,
            plan_path=source,
            plan_sha256="f" * 64,
            effective_uid=0,
            trusted_uid=os.getuid(),
        )


def test_resolves_only_exact_unified_step_membership(tmp_path: Path) -> None:
    _, proc_root, cgroup_root, _ = _spool(tmp_path)
    result = resolve_production_slurm_task_step_cgroup(
        task_pid=700, job_id=14242, step_id="14242.0",
        proc_root=proc_root, cgroup_root=cgroup_root,
    )
    assert result == cgroup_root / "slurm/job_14242/step_0"
    (proc_root / "700/cgroup").write_text(
        "0::/slurm/job_14242\n", encoding="ascii"
    )
    with pytest.raises(
        ProductionDistributedSlurmLaunchLinuxError,
        match="exact Slurm step",
    ):
        resolve_production_slurm_task_step_cgroup(
            task_pid=700, job_id=14242, step_id="14242.0",
            proc_root=proc_root, cgroup_root=cgroup_root,
        )


def test_publishes_native_activation_subject_without_false_task_count(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)
    cgroup = cgroup_root / "slurm/job_14242/step_0"

    fork = publish_production_slurm_activation_subject(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        local_task_id=0,
        task_pid=700,
        observed_at_utc=NOW,
        effective_uid=0,
        trusted_uid=uid,
        observed_host_name=NODE,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
        subject_observer=lambda **_: _subject(cgroup.stat().st_ino),
    )

    spool = production_slurm_hook_spool(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        trusted_uid=uid,
    )
    assert fork.local_task_id == 0
    assert load_production_slurm_task_subject(
        spool=spool,
        node_name=NODE,
        local_task_id=0,
        trusted_uid=uid,
    ) == _subject(cgroup.stat().st_ino)
    assert not (spool.registrations / f"{NODE}.json").exists()


def test_publishes_later_native_rank_subject_without_reactivating_sensors(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)
    cgroup = cgroup_root / "slurm/job_14242/step_0"

    fork = publish_production_slurm_rank_subject(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        local_task_id=1,
        task_pid=700,
        observed_at_utc=NOW,
        effective_uid=0,
        trusted_uid=uid,
        observed_host_name=NODE,
        proc_root=proc_root,
        cgroup_root=cgroup_root,
        subject_observer=lambda **_: _subject(cgroup.stat().st_ino),
    )

    spool = production_slurm_hook_spool(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        trusted_uid=uid,
    )
    assert fork.local_task_id == 1
    assert load_production_slurm_task_subject(
        spool=spool,
        node_name=NODE,
        local_task_id=1,
        trusted_uid=uid,
    ) == _subject(cgroup.stat().st_ino)
    assert not (spool.subjects / f"{NODE}.0.json").exists()
    assert not (spool.registrations / f"{NODE}.json").exists()


def test_rank_subject_observation_failure_retains_bounded_cause(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)

    def fail_subject_observation(**_arguments: object) -> object:
        raise RuntimeError("cgroup_id disagrees with process membership")

    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match=(
            "rank subject observation failed; caused_by=RuntimeError: "
            "cgroup_id disagrees with process membership"
        ),
    ):
        publish_production_slurm_rank_subject(
            coordination_root=root,
            job_id=14242,
            step_number=0,
            local_task_id=1,
            task_pid=700,
            observed_at_utc=datetime.now(timezone.utc),
            effective_uid=0,
            trusted_uid=uid,
            observed_host_name=NODE,
            proc_root=proc_root,
            cgroup_root=cgroup_root,
            subject_observer=fail_subject_observation,  # type: ignore[arg-type]
        )


def test_publishes_and_consumes_exact_root_owned_authorization(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)
    cgroup = cgroup_root / "slurm/job_14242/step_0"
    fork = publish_production_slurm_post_fork(
        coordination_root=root, job_id=14242, step_number=0,
        local_task_id=0, task_pid=700, observed_at_utc=NOW,
        effective_uid=0, trusted_uid=uid, observed_host_name=NODE,
        proc_root=proc_root, cgroup_root=cgroup_root,
        subject_observer=lambda **_: _subject(cgroup.stat().st_ino),
    )
    spool = production_slurm_hook_spool(
        coordination_root=root, job_id=14242, step_number=0,
        trusted_uid=uid,
    )
    plan = _plan()
    plan_sha256 = production_distributed_capture_sha256(plan)
    registration_payload = (spool.registrations / f"{NODE}.json").read_bytes()
    registration = decode_production_distributed_network_scope_record(
        registration_payload
    )
    assert load_production_slurm_task_subject(
        spool=spool,
        node_name=NODE,
        local_task_id=0,
        trusted_uid=uid,
    ) == _subject(cgroup.stat().st_ino)
    network = admit_production_distributed_network_scope(
        plan=plan, plan_sha256=plan_sha256, step_id="14242.0",
        registrations=(registration,), admitted_at_utc=NOW,
    )
    allocation = ProductionDistributedLaunchAuthorization(
        run_id=plan.run_id, job_id=plan.job_id, plan_sha256=plan_sha256,
        registration_set_sha256="f" * 64, expected_nodes=plan.expected_nodes,
        authorized_at_utc=NOW,
    )
    allocation_sha256 = hashlib.sha256(
        encode_production_distributed_capture_record(allocation)
    ).hexdigest()
    assert publish_production_slurm_allocation_authorization(
        spool=spool,
        authorization=allocation,
        trusted_uid=uid,
    ) == allocation_sha256
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="could not be published",
    ):
        publish_production_slurm_allocation_authorization(
            spool=spool,
            authorization=allocation,
            trusted_uid=uid,
        )
    network_sha256 = hashlib.sha256(
        encode_production_distributed_network_scope_record(network)
    ).hexdigest()
    authorization = authorize_production_distributed_slurm_tasks(
        plan=plan, plan_sha256=plan_sha256,
        allocation_authorization=allocation,
        allocation_authorization_sha256=allocation_sha256,
        network_admission=network,
        network_admission_sha256=network_sha256,
        registrations=(registration,), task_forks=(fork,),
        authorized_at_utc=NOW,
    )[0]
    write_production_distributed_slurm_launch_record(
        spool.authorizations / f"{NODE}.0.json", authorization
    )

    fork_path = spool.forks / f"{NODE}.0.json"
    delayed_fork_path = spool.forks / f".{NODE}.0.delayed"
    fork_path.rename(delayed_fork_path)

    def publish_delayed_fork(*, target: Path, timeout_seconds: float) -> bool:
        assert target == fork_path
        assert timeout_seconds > 0
        delayed_fork_path.rename(fork_path)
        return True

    consumed = await_production_slurm_task_authorization(
        coordination_root=root, job_id=14242, step_number=0,
        local_task_id=0, task_pid=700, timeout_seconds=0.1,
        effective_uid=0, trusted_uid=uid, observed_host_name=NODE,
        event_waiter=publish_delayed_fork,
    )
    assert consumed == authorization
    assert load_production_slurm_hook_plan(
        spool=spool, trusted_uid=uid
    ) == (plan, plan_sha256)
    assert load_production_slurm_allocation_authorization(
        spool=spool, trusted_uid=uid
    ) == (allocation, allocation_sha256)
    assert await_production_slurm_post_fork_records(
        spool=spool, node_name=NODE, local_task_id=0,
        timeout_seconds=0.1, trusted_uid=uid,
    ) == (registration, fork)


def test_loads_only_plan_bound_node_capture_failure(tmp_path: Path) -> None:
    root, _, _, uid = _spool(tmp_path)
    spool = production_slurm_hook_spool(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        trusted_uid=uid,
    )
    plan = _plan()
    failure = ProductionNodeCaptureFailure(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name=NODE,
        boot_id=BOOT,
        reason_code="node-activation-failed",
        evidence_sha256="9" * 64,
        failed_at_utc=NOW,
    )
    write_production_distributed_capture_record(
        spool.step / f"capture-failure.{NODE}.json", failure
    )
    assert load_production_slurm_node_capture_failure(
        spool=spool,
        node_name=NODE,
        trusted_uid=uid,
    ) == failure


def test_refuses_semantically_disagreeing_post_fork_records(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)
    cgroup = cgroup_root / "slurm/job_14242/step_0"
    publish_production_slurm_post_fork(
        coordination_root=root, job_id=14242, step_number=0,
        local_task_id=0, task_pid=700, observed_at_utc=NOW,
        effective_uid=0, trusted_uid=uid, observed_host_name=NODE,
        proc_root=proc_root, cgroup_root=cgroup_root,
        subject_observer=lambda **_: _subject(cgroup.stat().st_ino),
    )
    spool = production_slurm_hook_spool(
        coordination_root=root, job_id=14242, step_number=0,
        trusted_uid=uid,
    )
    registration = decode_production_distributed_network_scope_record(
        (spool.registrations / f"{NODE}.json").read_bytes()
    )
    mismatched = type(registration)(
        **{
            **registration.__dict__,
            "subject_identity_sha256": "0" * 64,
        }
    )
    (spool.registrations / f"{NODE}.json").unlink()
    (spool.registrations / f"{NODE}.json").write_bytes(
        encode_production_distributed_network_scope_record(mismatched)
    )
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="registration and task identity disagree",
    ):
        await_production_slurm_post_fork_records(
            spool=spool, node_name=NODE, local_task_id=0,
            timeout_seconds=0.1, trusted_uid=uid,
        )


def test_refuses_untrusted_effective_uid(tmp_path: Path) -> None:
    root, _, _, uid = _spool(tmp_path)
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="trusted root boundary",
    ):
        publish_production_slurm_post_fork(
            coordination_root=root, job_id=14242, step_number=0,
            local_task_id=0, task_pid=700, observed_at_utc=NOW,
            effective_uid=1, trusted_uid=uid,
        )


def test_loads_only_node_configuration_bound_to_the_spool_plan(
    tmp_path: Path,
) -> None:
    root, _, _, uid = _spool(tmp_path)
    spool = production_slurm_hook_spool(
        coordination_root=root, job_id=14242, step_number=0,
        trusted_uid=uid,
    )
    configuration = _node_configuration()
    write_production_distributed_launch_node_configuration(
        spool.step / "node-transport.json", configuration
    )
    assert load_production_slurm_node_launch_configuration(
        spool=spool, trusted_uid=uid
    ) == configuration


def test_admission_probe_bypasses_absent_step_and_accepts_complete_step(
    tmp_path: Path,
) -> None:
    uid = os.getuid()
    absent = tmp_path / "absent"
    absent.mkdir()
    assert not probe_production_slurm_hook_admission(
        coordination_root=absent,
        job_id=14242,
        step_number=0,
        effective_uid=0,
        trusted_uid=uid,
        observed_host_name=NODE,
    )

    root, _, _, _ = _spool(tmp_path)
    spool = production_slurm_hook_spool(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        trusted_uid=uid,
    )
    write_production_distributed_launch_node_configuration(
        spool.step / "node-transport.json", _node_configuration()
    )
    assert probe_production_slurm_hook_admission(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        effective_uid=0,
        trusted_uid=uid,
        observed_host_name=NODE,
    )


def test_admission_probe_fails_closed_after_step_boundary_exists(
    tmp_path: Path,
) -> None:
    root, _, _, uid = _spool(tmp_path)
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="unavailable or unsafe",
    ):
        probe_production_slurm_hook_admission(
            coordination_root=root,
            job_id=14242,
            step_number=0,
            effective_uid=0,
            trusted_uid=uid,
            observed_host_name=NODE,
        )


def test_admission_probe_refuses_a_different_executing_node(
    tmp_path: Path,
) -> None:
    root, _, _, uid = _spool(tmp_path)
    spool = production_slurm_hook_spool(
        coordination_root=root,
        job_id=14242,
        step_number=0,
        trusted_uid=uid,
    )
    write_production_distributed_launch_node_configuration(
        spool.step / "node-transport.json", _node_configuration()
    )
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="executing Slurm step",
    ):
        probe_production_slurm_hook_admission(
            coordination_root=root,
            job_id=14242,
            step_number=0,
            effective_uid=0,
            trusted_uid=uid,
            observed_host_name="white-lion-node4",
        )


def test_existing_unsafe_authorization_is_not_retried_as_absent(
    tmp_path: Path,
) -> None:
    root, proc_root, cgroup_root, uid = _spool(tmp_path)
    cgroup = cgroup_root / "slurm/job_14242/step_0"
    publish_production_slurm_post_fork(
        coordination_root=root, job_id=14242, step_number=0,
        local_task_id=0, task_pid=700, observed_at_utc=NOW,
        effective_uid=0, trusted_uid=uid, observed_host_name=NODE,
        proc_root=proc_root, cgroup_root=cgroup_root,
        subject_observer=lambda **_: _subject(cgroup.stat().st_ino),
    )
    spool = production_slurm_hook_spool(
        coordination_root=root, job_id=14242, step_number=0,
        trusted_uid=uid,
    )
    (spool.authorizations / f"{NODE}.0.json").symlink_to(
        spool.forks / f"{NODE}.0.json"
    )
    with pytest.raises(
        ProductionDistributedSlurmHookHelperError,
        match="unavailable or unsafe",
    ):
        await_production_slurm_task_authorization(
            coordination_root=root, job_id=14242, step_number=0,
            local_task_id=0, task_pid=700, timeout_seconds=1,
            effective_uid=0, trusted_uid=uid, observed_host_name=NODE,
        )
