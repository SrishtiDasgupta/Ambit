from __future__ import annotations

import dataclasses
import hashlib
import os
from pathlib import Path

import pytest

from src.ambit.pilot_harness_deployment_plan import (
    PilotHarnessArtifactBinding,
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from src.ambit.pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPathObservation,
    PilotHarnessPreflightDisposition,
    PilotHarnessPreflightFailureCode,
)
from src.ambit.pilot_harness_preflight_linux import (
    DefaultPilotHarnessLinuxPreflightSystem,
    PilotHarnessClusterProbeCapture,
    PilotHarnessLinuxPreflightError,
    collect_pilot_harness_linux_preflight,
)
from src.ambit.storage.json_pilot_harness_deployment_plan import (
    encode_pilot_harness_deployment_plan,
)


PLAN_PATH = Path("/var/lib/ambit/pilot/plans/ambit-pilot-001.json")


def plan() -> PilotHarnessDeploymentPlan:
    roles = tuple(PilotHarnessArtifactRole)
    paths = (
        "/var/lib/ambit/pilot/staging/ambit-pilot-001/ambit-pilot-harness-v01.pyz",
        "/usr/bin/python3.10",
        "/opt/ambit/ambit-process-collector-v01",
        "/opt/ambit/process_lifecycle_v01.bpf.o",
        "/usr/bin/scontrol",
        "/usr/bin/sacct",
        "/usr/lib/linux-tools-5.15.0-194/bpftool",
    )
    modes = (0o555, 0o755, 0o555, 0o444, 0o755, 0o755, 0o755)
    return PilotHarnessDeploymentPlan(
        run_id="ambit-pilot-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        expected_submitter_uid=39200065,
        batch_plan_path=Path("/var/lib/ambit/pilot/plans/pilot-batch-plan.json"),
        batch_plan_sha256="1" * 64,
        coordination_root=Path("/nfshome/user_srishti/pilot/coordination"),
        evidence_root=Path("/var/lib/ambit/pilot/evidence/ambit-pilot-001"),
        eligible_nodes=("white-lion-node1", "white-lion-node2"),
        artifacts=tuple(
            PilotHarnessArtifactBinding(
                role=role,
                path=Path(path),
                sha256=str(index) * 64,
                mode=mode,
            )
            for index, (role, path, mode) in enumerate(
                zip(roles, paths, modes), start=2
            )
        ),
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )


def regular(path: Path, uid: int, mode: int, digest: str) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.REGULAR,
        owner_uid=uid,
        mode=mode,
        sha256=digest,
    )


def directory(path: Path, uid: int, mode: int) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=path,
        kind=PilotHarnessPathKind.DIRECTORY,
        owner_uid=uid,
        mode=mode,
        sha256=None,
    )


class FakeLinuxSystem:
    def __init__(self, value: PilotHarnessDeploymentPlan) -> None:
        self.plan_bytes = encode_pilot_harness_deployment_plan(value)
        self.events: list[str] = []
        self.run_calls: list[tuple[tuple[str, ...], int]] = []
        self.paths = {
            Path("/sys/kernel/btf/vmlinux"): regular(
                Path("/sys/kernel/btf/vmlinux"), 0, 0o444, "a" * 64
            ),
            value.batch_plan_path: regular(
                value.batch_plan_path, 0, 0o400, value.batch_plan_sha256
            ),
            value.coordination_root: directory(
                value.coordination_root, value.expected_submitter_uid, 0o700
            ),
            value.evidence_root: PilotHarnessPathObservation(
                path=value.evidence_root,
                kind=PilotHarnessPathKind.MISSING,
                owner_uid=None,
                mode=None,
                sha256=None,
            ),
            value.evidence_root.parent: directory(value.evidence_root.parent, 0, 0o700),
            **{
                binding.path: regular(
                    binding.path, 0, binding.mode, binding.sha256
                )
                for binding in value.artifacts
            },
        }
        self.cluster_capture = PilotHarnessClusterProbeCapture(
            status=PilotHarnessClusterProbeStatus.SUCCEEDED,
            argv=("/usr/bin/scontrol", "show", "config"),
            timeout_seconds=10,
            exit_code=0,
            stdout=b"ClusterName             = white-lion\n",
            stderr=b"",
        )

    def read_deployment_plan(self, path: Path) -> tuple[bytes, PilotHarnessPathObservation]:
        self.events.append(f"read-plan:{path}")
        return self.plan_bytes, regular(
            path,
            0,
            0o400,
            pilot_harness_deployment_plan_sha256(plan()),
        )

    def effective_uid(self) -> int:
        return 0

    def node_name(self) -> str:
        return "white-lion-node1"

    def boot_id(self) -> str:
        return "292742ba-1227-4ef5-972e-12856c2032cd"

    def kernel_release(self) -> str:
        return "5.15.0-194-generic"

    def cgroup_filesystem(self) -> str:
        return "cgroup2fs"

    def inspect_path(self, path: Path) -> PilotHarnessPathObservation:
        self.events.append(f"inspect:{path}")
        return self.paths[path]

    def run_cluster_probe(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> PilotHarnessClusterProbeCapture:
        self.events.append("run-cluster-probe")
        self.run_calls.append((argv, timeout_seconds))
        return dataclasses.replace(self.cluster_capture, argv=argv)


def test_linux_observer_verifies_everything_before_exact_scontrol_execution() -> None:
    expected = plan()
    system = FakeLinuxSystem(expected)
    capture = collect_pilot_harness_linux_preflight(
        PLAN_PATH,
        pilot_harness_deployment_plan_sha256(expected),
        system=system,
    )

    assert capture.plan == expected
    assert capture.result.disposition is PilotHarnessPreflightDisposition.PASS
    assert system.run_calls == [(('/usr/bin/scontrol', 'show', 'config'), 10)]
    assert system.events[-1] == "run-cluster-probe"
    assert all(event.startswith("inspect:") for event in system.events[1:-1])


def test_unsafe_scontrol_is_recorded_and_never_executed() -> None:
    expected = plan()
    system = FakeLinuxSystem(expected)
    scontrol = next(
        binding
        for binding in expected.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    )
    system.paths[scontrol.path] = regular(
        scontrol.path, 1000, 0o755, "f" * 64
    )

    capture = collect_pilot_harness_linux_preflight(
        PLAN_PATH,
        pilot_harness_deployment_plan_sha256(expected),
        system=system,
    )

    assert system.run_calls == []
    assert capture.cluster_probe.status is PilotHarnessClusterProbeStatus.SKIPPED_UNSAFE
    assert PilotHarnessPreflightFailureCode.CLUSTER_PROBE_UNAVAILABLE in (
        capture.result.failure_codes
    )
    assert PilotHarnessPreflightFailureCode.ARTIFACT_UNSAFE in capture.result.failure_codes
    assert PilotHarnessPreflightFailureCode.ARTIFACT_MISMATCH in capture.result.failure_codes


@pytest.mark.parametrize(
    "status",
    (PilotHarnessClusterProbeStatus.FAILED, PilotHarnessClusterProbeStatus.TIMED_OUT),
)
def test_failed_or_timed_out_scontrol_is_preserved(
    status: PilotHarnessClusterProbeStatus,
) -> None:
    expected = plan()
    system = FakeLinuxSystem(expected)
    system.cluster_capture = PilotHarnessClusterProbeCapture(
        status=status,
        argv=("/usr/bin/scontrol", "show", "config"),
        timeout_seconds=10,
        exit_code=1 if status is PilotHarnessClusterProbeStatus.FAILED else None,
        stdout=b"partial-output",
        stderr=b"probe-error",
    )

    capture = collect_pilot_harness_linux_preflight(
        PLAN_PATH,
        pilot_harness_deployment_plan_sha256(expected),
        system=system,
    )

    assert capture.cluster_probe.stdout == b"partial-output"
    assert capture.cluster_probe.stderr == b"probe-error"
    assert PilotHarnessPreflightFailureCode.CLUSTER_PROBE_UNAVAILABLE in (
        capture.result.failure_codes
    )


@pytest.mark.parametrize(
    "stdout",
    (
        b"",
        b"ClusterName = one\nClusterName = two\n",
        b"ClusterName = white lion\n",
    ),
)
def test_invalid_successful_cluster_output_becomes_failed_probe(stdout: bytes) -> None:
    expected = plan()
    system = FakeLinuxSystem(expected)
    system.cluster_capture = dataclasses.replace(system.cluster_capture, stdout=stdout)

    capture = collect_pilot_harness_linux_preflight(
        PLAN_PATH,
        pilot_harness_deployment_plan_sha256(expected),
        system=system,
    )

    assert capture.cluster_probe.status is PilotHarnessClusterProbeStatus.FAILED
    assert capture.observation.cluster_name is None


def test_untrusted_deployment_plan_stops_before_host_inspection() -> None:
    expected = plan()
    system = FakeLinuxSystem(expected)

    with pytest.raises(PilotHarnessLinuxPreflightError, match="deployment plan"):
        collect_pilot_harness_linux_preflight(
            PLAN_PATH,
            "f" * 64,
            system=system,
        )
    assert system.events == [f"read-plan:{PLAN_PATH}"]
    assert system.run_calls == []


def test_default_linux_path_inspection_is_no_follow_and_hashes_exact_bytes(
    tmp_path: Path,
) -> None:
    system = DefaultPilotHarnessLinuxPreflightSystem()
    regular_path = tmp_path / "artifact"
    regular_path.write_bytes(b"exact-artifact\n")
    regular_path.chmod(0o400)
    directory_path = tmp_path / "private"
    directory_path.mkdir(mode=0o700)
    linked_path = tmp_path / "linked"
    linked_path.symlink_to(regular_path)

    observed = system.inspect_path(regular_path)
    assert observed.kind is PilotHarnessPathKind.REGULAR
    assert observed.owner_uid == os.geteuid()
    assert observed.mode == 0o400
    assert observed.sha256 == hashlib.sha256(b"exact-artifact\n").hexdigest()
    assert system.inspect_path(directory_path).kind is PilotHarnessPathKind.DIRECTORY
    assert system.inspect_path(linked_path).kind is PilotHarnessPathKind.SYMLINK
    assert system.inspect_path(tmp_path / "missing").kind is PilotHarnessPathKind.MISSING


def test_default_cluster_exec_failure_is_captured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    system = DefaultPilotHarnessLinuxPreflightSystem()

    def fail_exec(*args: object, **kwargs: object) -> None:
        raise OSError("injected exec failure")

    monkeypatch.setattr("subprocess.run", fail_exec)
    captured = system.run_cluster_probe(
        ("/usr/bin/scontrol", "show", "config"), 10
    )

    assert captured.status is PilotHarnessClusterProbeStatus.FAILED
    assert captured.exit_code is None
    assert captured.stdout == b""
    assert b"exec failure" in captured.stderr
