from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.pilot_apptainer_invocation import (
    LinuxNamespaceIdentity,
    LinuxNamespaceKind,
    PilotApptainerInvocationCandidate,
    PilotApptainerInvocationDisposition,
    PilotApptainerInvocationError,
    StableLinuxProcessSnapshot,
    hash_command_argv,
    qualify_apptainer_invocation,
)


RUN_ID = "ambit-identity-pilot-test-010"
BOOT_ID = "22222222-2222-4222-8222-222222222222"
JOB_ROOT = "/system.slice/slurmstepd.scope/job_14140"
STEP_ROOT = f"{JOB_ROOT}/step_0"
WITNESS_SHA = "a" * 64


def namespaces(*, mount: int) -> tuple[LinuxNamespaceIdentity, ...]:
    values = {
        LinuxNamespaceKind.CGROUP: 10,
        LinuxNamespaceKind.IPC: 11,
        LinuxNamespaceKind.MOUNT: mount,
        LinuxNamespaceKind.NETWORK: 13,
        LinuxNamespaceKind.PID: 14,
        LinuxNamespaceKind.USER: 15,
        LinuxNamespaceKind.UTS: 16,
    }
    return tuple(LinuxNamespaceIdentity(kind, inode) for kind, inode in values.items())


def process(
    pid: int,
    start: int,
    *,
    mount: int,
    executable_sha256: str,
) -> StableLinuxProcessSnapshot:
    return StableLinuxProcessSnapshot(
        boot_id=BOOT_ID,
        pid=pid,
        start_ticks=start,
        user_ids=(39200065,) * 4,
        cgroup_path=f"{STEP_ROOT}/user/task_0",
        cgroup_id=22_000,
        executable_sha256=executable_sha256,
        namespace_identities=namespaces(mount=mount),
        mountinfo_sha256="b" * 64,
    )


def candidate() -> PilotApptainerInvocationCandidate:
    return PilotApptainerInvocationCandidate(
        run_id=RUN_ID,
        cluster_name="white-lion",
        job_id=14140,
        step_id="14140.0",
        node_name="white-lion-node1",
        invocation_ordinal=1,
        sif_sha256="c" * 64,
        command_argv_sha256="d" * 64,
        expected_witness_sha256=WITNESS_SHA,
        job_root_cgroup_path=JOB_ROOT,
        step_root_cgroup_path=STEP_ROOT,
        gate_process=process(100, 1000, mount=101, executable_sha256="e" * 64),
        witness_process=process(120, 1200, mount=202, executable_sha256=WITNESS_SHA),
    )


def test_distinct_mount_namespace_and_exact_witness_qualify_trace_local_invocation() -> None:
    result = qualify_apptainer_invocation(candidate())

    assert result.disposition is PilotApptainerInvocationDisposition.QUALIFIED
    assert result.failures == ()
    assert result.invocation_identity is not None
    assert result.invocation_identity.startswith("apptainer-invocation-sha256:")
    assert result.worker_binding_status == "witness-awaiting-worker-exec"


@pytest.mark.parametrize(
    ("change", "failure"),
    [
        ("same-mount", "mount-namespace-not-distinct"),
        ("wrong-witness", "witness-executable-mismatch"),
        ("outside-step", "witness-outside-step-cgroup"),
    ],
)
def test_unsupported_invocation_claims_are_rejected(change: str, failure: str) -> None:
    value = candidate()
    if change == "same-mount":
        witness = replace(value.witness_process, namespace_identities=namespaces(mount=101))
    elif change == "wrong-witness":
        witness = replace(value.witness_process, executable_sha256="f" * 64)
    else:
        witness = replace(value.witness_process, cgroup_path=f"{JOB_ROOT}/step_batch/user/task_0")

    result = qualify_apptainer_invocation(replace(value, witness_process=witness))

    assert result.disposition is PilotApptainerInvocationDisposition.REJECTED
    assert failure in result.failures
    assert result.invocation_identity is None


def test_snapshot_requires_all_namespace_types_exactly_once() -> None:
    with pytest.raises(PilotApptainerInvocationError, match="namespace"):
        replace(
            candidate().witness_process,
            namespace_identities=namespaces(mount=202)[:-1],
        )


def test_command_argv_hash_is_canonical_and_preserves_argument_boundaries() -> None:
    first = hash_command_argv(("/opt/ambit/bin/worker", "a b", "c"))
    same = hash_command_argv(("/opt/ambit/bin/worker", "a b", "c"))
    changed = hash_command_argv(("/opt/ambit/bin/worker", "a", "b c"))

    assert first == same
    assert first != changed
    assert len(first) == 64
    with pytest.raises(PilotApptainerInvocationError):
        hash_command_argv(())


def test_identity_is_deterministic_but_changes_with_bound_sif_or_process() -> None:
    original = qualify_apptainer_invocation(candidate()).invocation_identity
    assert qualify_apptainer_invocation(candidate()).invocation_identity == original
    assert qualify_apptainer_invocation(
        replace(candidate(), sif_sha256="9" * 64)
    ).invocation_identity != original
    assert qualify_apptainer_invocation(
        replace(
            candidate(),
            witness_process=replace(candidate().witness_process, start_ticks=1201),
        )
    ).invocation_identity != original
