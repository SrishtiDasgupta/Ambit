from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.production_seven_channel_qualification_linux_cli import (
    _invocation,
    parser,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


def _file(path: Path, payload: bytes = b"artifact\n", mode: int = 0o600) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(mode)
    return path


def _argv(tmp_path: Path) -> list[str]:
    run = tmp_path / "run"
    artifacts = tmp_path / "artifacts"
    compatibility = _file(artifacts / "compatibility-manifest.json")
    workload = _file(artifacts / "workload", b"workload\n", 0o555)
    common = {
        name: _file(artifacts / name, name.encode() + b"\n", 0o555)
        for name in (
            "apptainer",
            "image.sif",
            "gate",
            "scontrol",
            "cgroup-probe",
            "python",
            "process-collector",
            "process.bpf.o",
            "filesystem-collector",
            "filesystem.bpf.o",
            "network-lifecycle-collector",
            "network-lifecycle.bpf.o",
            "network-connect-collector",
            "network-connect.bpf.o",
            "network-dns-collector",
            "network-dns.bpf.o",
        )
    }
    classification = _file(artifacts / "credential-classification.json")
    values = [
        "production-seven-channel-20261015-001",
        str(run),
        str(tmp_path / "barrier"),
        "--nonce",
        "1" * 64,
        "--coordinator-sha256",
        "2" * 64,
        "--cluster-name",
        "white-lion",
        "--compatibility-manifest",
        str(compatibility),
        "--compatibility-manifest-sha256",
        hashlib.sha256(compatibility.read_bytes()).hexdigest(),
        "--apptainer",
        str(common["apptainer"]),
        "--apptainer-sha256",
        hashlib.sha256(common["apptainer"].read_bytes()).hexdigest(),
        "--sif",
        str(common["image.sif"]),
        "--sif-sha256",
        hashlib.sha256(common["image.sif"].read_bytes()).hexdigest(),
        "--gate",
        str(common["gate"]),
        "--gate-sha256",
        hashlib.sha256(common["gate"].read_bytes()).hexdigest(),
        "--scontrol",
        str(common["scontrol"]),
        "--scontrol-sha256",
        hashlib.sha256(common["scontrol"].read_bytes()).hexdigest(),
        "--collector-host",
        "white-lion-node3",
        "--job-id",
        "14156",
        "--step-holder-ready",
        str(tmp_path / "step-ready.json"),
        "--execution-uid",
        "39200065",
        "--execution-gid",
        "39200065",
        "--cgroup-probe",
        str(common["cgroup-probe"]),
        "--runtime-identity",
        str(common["python"]),
        "--process-collector",
        str(common["process-collector"]),
        "--process-bpf",
        str(common["process.bpf.o"]),
        "--filesystem-collector",
        str(common["filesystem-collector"]),
        "--filesystem-bpf",
        str(common["filesystem.bpf.o"]),
        "--network-lifecycle-collector",
        str(common["network-lifecycle-collector"]),
        "--network-lifecycle-bpf",
        str(common["network-lifecycle.bpf.o"]),
        "--network-connect-collector",
        str(common["network-connect-collector"]),
        "--network-connect-bpf",
        str(common["network-connect.bpf.o"]),
        "--network-dns-collector",
        str(common["network-dns-collector"]),
        "--network-dns-bpf",
        str(common["network-dns.bpf.o"]),
        "--workload",
        str(workload),
        "--workload-sha256",
        hashlib.sha256(workload.read_bytes()).hexdigest(),
        "--credential-classification",
        str(classification),
    ]
    for channel in SensorChannel:
        configuration = _file(artifacts / f"{channel.value}-configuration.json")
        implementation = _file(artifacts / f"{channel.value}-implementation.json")
        verifier = _file(artifacts / f"{channel.value}-verifier.py")
        values.extend(
            (
                "--channel-control",
                channel.value,
                str(configuration),
                str(implementation),
                "--verifier",
                channel.value,
                str(verifier),
                hashlib.sha256(verifier.read_bytes()).hexdigest(),
            )
        )
    return values


def test_cli_builds_the_frozen_in_allocation_transaction(tmp_path: Path) -> None:
    arguments = parser().parse_args(_argv(tmp_path))
    invocation = _invocation(
        arguments,
        environment={"SLURM_JOB_ID": "14156", "SLURM_STEP_ID": "0"},
        controller_observed_identity=(
            "linux-process-observed:292742ba-1227-4ef5-972e-12856c2032cd:10:20"
        ),
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
    )

    assert invocation.configuration.activation_template.launch.run_id == (
        "production-seven-channel-20261015-001"
    )
    assert invocation.configuration.activation_template.launch.runtime_options == (
        "--containall",
        "--no-pid",
        "--cleanenv",
        "--env",
        "SLURM_JOB_ID=14156",
        "--env",
        "SLURM_STEP_ID=0",
        "--bind",
        f"{tmp_path / 'barrier'}:{tmp_path / 'barrier'}",
        "--bind",
        f"{tmp_path / 'artifacts' / 'gate'}:{tmp_path / 'artifacts' / 'gate'}:ro",
        "--bind",
        f"{tmp_path / 'artifacts' / 'image.sif'}:{tmp_path / 'artifacts' / 'image.sif'}:ro",
        "--bind",
        f"{tmp_path / 'artifacts' / 'workload'}:{tmp_path / 'artifacts' / 'workload'}:ro",
    )
    assert invocation.configuration.activation_template.launch.execution_uid == 39200065
    assert invocation.configuration.activation_template.launch.execution_gid == 39200065
    assert invocation.configuration.activation_template.verifier_implementation_sha256 == tuple(
        (
            channel,
            hashlib.sha256(
                (tmp_path / "artifacts" / f"{channel.value}-verifier.py").read_bytes()
            ).hexdigest(),
        )
        for channel in SensorChannel
    )
    assert tuple(item[0] for item in invocation.controls.channels) == tuple(
        SensorChannel
    )
    assert invocation.configuration.terminal.slurm_handoff_relative_path == (
        "terminal/slurm-handoff"
    )
    assert invocation.configuration.workflow_state.destination == (
        tmp_path / "run" / "workflow-state-source"
    )
    assert invocation.configuration.workflow_state.controller.canonical_identity == (
        f"production-seven-channel-coordinator-sha256:{'2' * 64}"
    )


def test_cli_requires_a_real_slurm_step_and_frozen_channel_order(
    tmp_path: Path,
) -> None:
    arguments = parser().parse_args(_argv(tmp_path))
    with pytest.raises(ValueError, match="active Slurm step"):
        _invocation(
            arguments,
            environment={},
            controller_observed_identity="linux-process-observed:test",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        )

    arguments.channel_control = tuple(reversed(arguments.channel_control))
    with pytest.raises(ValueError, match="channel controls"):
        _invocation(
            arguments,
            environment={"SLURM_JOB_ID": "14156", "SLURM_STEP_ID": "0"},
            controller_observed_identity="linux-process-observed:test",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        )


def test_cli_rejects_a_substituted_verifier_source(tmp_path: Path) -> None:
    arguments = parser().parse_args(_argv(tmp_path))
    arguments.verifier[0][2] = "f" * 64
    with pytest.raises(ValueError, match="verifier digest disagrees"):
        _invocation(
            arguments,
            environment={"SLURM_JOB_ID": "14156", "SLURM_STEP_ID": "0"},
            controller_observed_identity="linux-process-observed:test",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        )
