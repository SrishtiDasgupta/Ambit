from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from src.ambit.production_apptainer_launcher_linux import (
    ProductionApptainerLaunchRequest,
    ProductionApptainerLauncherLinuxError,
    launch_production_apptainer_gate,
    terminate_production_apptainer_launch,
)


RUN_ID = "production-lifecycle-20261015-001"
NONCE = "1" * 64
COMMAND = ("/opt/ambit/bin/workload", "--input", "/data/input.csv")


class FakeProcess:
    def __init__(self, pid: int = 912, returncode: int | None = None) -> None:
        self.pid = pid
        self.returncode = returncode
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        if self.returncode is None:
            self.returncode = 0
        return self.returncode

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def request(tmp_path: Path) -> ProductionApptainerLaunchRequest:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    barrier = tmp_path / "barrier"
    barrier.mkdir(mode=0o700)
    apptainer = tmp_path / "bin" / "apptainer"
    apptainer.parent.mkdir()
    apptainer.write_bytes(b"apptainer executable\n")
    apptainer.chmod(0o700)
    sif = tmp_path / "qualified.sif"
    sif.write_bytes(b"qualified image\n")
    gate = tmp_path / "bin" / "ambit-production-gate-v01"
    gate.write_bytes(b"production gate executable\n")
    gate.chmod(0o700)
    return ProductionApptainerLaunchRequest(
        coordination_root=root,
        barrier_root=barrier,
        run_id=RUN_ID,
        nonce=NONCE,
        cluster_name="white-lion",
        apptainer_path=apptainer,
        apptainer_sha256=sha256(apptainer),
        sif_path=sif,
        sif_sha256=sha256(sif),
        gate_path=gate,
        gate_sha256=sha256(gate),
        execution_uid=os.getuid(),
        execution_gid=os.getgid(),
        command_argv=COMMAND,
        runtime_options=(
            "--cleanenv",
            "--containall",
            "--bind",
            f"{root}:{root}",
        ),
        live_relative_path="live/apptainer",
        configuration_relative_path="controls/apptainer/configuration.json",
        implementation_manifest_relative_path=(
            "controls/apptainer/implementation.json"
        ),
    )


def test_launcher_spawns_exact_shell_free_command_and_records_owned_lifetime(
    tmp_path: Path,
) -> None:
    configured = request(tmp_path)
    captured: dict[str, object] = {}
    process = FakeProcess()

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        captured["argv"] = argv
        captured["kwargs"] = kwargs
        return process

    launched = launch_production_apptainer_gate(
        configured,
        popen=popen,
        process_start_observer=lambda pid: 444 if pid == process.pid else 0,
        environment={"SLURM_JOB_ID": "14156", "SLURM_STEP_ID": "0"},
    )

    expected = (
        str(configured.apptainer_path),
        "exec",
        *configured.runtime_options,
        str(configured.sif_path),
        str(configured.gate_path),
        "--coordination-root",
        str(configured.barrier_root),
        "--run-id",
        RUN_ID,
        "--nonce",
        NONCE,
        "--cluster-name",
        "white-lion",
        "--sif-path",
        str(configured.sif_path),
        "--sif-sha256",
        configured.sif_sha256,
        "--",
        *COMMAND,
    )
    assert tuple(captured["argv"]) == expected
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["cwd"] == str(configured.barrier_root)
    assert captured["kwargs"]["user"] == os.getuid()
    assert captured["kwargs"]["group"] == os.getgid()
    assert launched.process is process
    assert launched.activation.launcher_pid == process.pid
    assert launched.activation.launcher_process_start_ticks == 444
    assert launched.activation.launch_argv == expected
    assert launched.activation.runtime_options == configured.runtime_options
    document = json.loads(launched.launch_record_path.read_bytes())
    assert document["launcher_pid"] == process.pid
    assert document["launcher_process_start_ticks"] == 444
    assert document["launch_argv"] == list(expected)
    assert launched.launch_record_path.stat().st_mode & 0o777 == 0o600


def test_launcher_default_environment_does_not_inherit_root_credentials(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configured = request(tmp_path)
    captured: dict[str, object] = {}
    monkeypatch.setenv("SLURM_JOB_ID", "14156")
    monkeypatch.setenv("SLURM_STEP_ID", "0")
    monkeypatch.setenv("ROOT_SECRET", "must-not-cross")

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        del argv
        captured.update(kwargs)
        return FakeProcess()

    launch_production_apptainer_gate(
        configured,
        popen=popen,
        process_start_observer=lambda pid: 444,
    )

    assert captured["env"] == {
        "PATH": "/usr/bin:/bin",
        "LANG": "C",
        "SLURM_JOB_ID": "14156",
        "SLURM_STEP_ID": "0",
    }


def test_launcher_rejects_input_digest_before_spawning(tmp_path: Path) -> None:
    configured = request(tmp_path)
    configured.apptainer_path.write_bytes(b"substituted\n")
    called = False

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        del argv, kwargs
        nonlocal called
        called = True
        return FakeProcess()

    with pytest.raises(ProductionApptainerLauncherLinuxError, match="Apptainer"):
        launch_production_apptainer_gate(
            configured,
            popen=popen,
            process_start_observer=lambda pid: pid,
        )
    assert called is False


def test_launcher_rejects_gate_digest_before_spawning(tmp_path: Path) -> None:
    configured = request(tmp_path)
    configured.gate_path.write_bytes(b"substituted gate\n")
    called = False

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        del argv, kwargs
        nonlocal called
        called = True
        return FakeProcess()

    with pytest.raises(ProductionApptainerLauncherLinuxError, match="gate"):
        launch_production_apptainer_gate(
            configured,
            popen=popen,
            process_start_observer=lambda pid: pid,
        )
    assert called is False


def test_launcher_rejects_gate_changed_during_spawn(tmp_path: Path) -> None:
    configured = request(tmp_path)
    process = FakeProcess()

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        del argv, kwargs
        configured.gate_path.write_bytes(b"changed during spawn\n")
        return process

    with pytest.raises(ProductionApptainerLauncherLinuxError, match="gate"):
        launch_production_apptainer_gate(
            configured,
            popen=popen,
            process_start_observer=lambda pid: 444,
        )
    assert process.terminated is True


def test_launcher_rejects_a_barrier_not_private_to_the_execution_identity(
    tmp_path: Path,
) -> None:
    configured = request(tmp_path)
    configured.barrier_root.chmod(0o755)
    called = False

    def popen(argv: list[str], **kwargs: object) -> FakeProcess:
        del argv, kwargs
        nonlocal called
        called = True
        return FakeProcess()

    with pytest.raises(
        ProductionApptainerLauncherLinuxError,
        match="barrier root",
    ):
        launch_production_apptainer_gate(
            configured,
            popen=popen,
            process_start_observer=lambda pid: pid,
        )
    assert called is False


def test_launcher_rejects_process_that_exits_before_identity_capture(
    tmp_path: Path,
) -> None:
    configured = request(tmp_path)
    process = FakeProcess(returncode=70)

    with pytest.raises(ProductionApptainerLauncherLinuxError, match="before identity"):
        launch_production_apptainer_gate(
            configured,
            popen=lambda argv, **kwargs: process,
            process_start_observer=lambda pid: 444,
        )
    assert not configured.coordination_root.joinpath(
        "apptainer-launch.json"
    ).exists()


def test_launcher_terminates_only_owned_process_when_identity_capture_fails(
    tmp_path: Path,
) -> None:
    configured = request(tmp_path)
    process = FakeProcess()

    def fail(pid: int) -> int:
        del pid
        raise OSError("proc unavailable")

    with pytest.raises(ProductionApptainerLauncherLinuxError, match="identity"):
        launch_production_apptainer_gate(
            configured,
            popen=lambda argv, **kwargs: process,
            process_start_observer=fail,
        )
    assert process.terminated is True
    assert not configured.coordination_root.joinpath(
        "apptainer-launch.json"
    ).exists()


def test_launcher_exposes_idempotent_owned_process_termination(
    tmp_path: Path,
) -> None:
    configured = request(tmp_path)
    process = FakeProcess()
    launched = launch_production_apptainer_gate(
        configured,
        popen=lambda argv, **kwargs: process,
        process_start_observer=lambda pid: 444,
    )

    terminate_production_apptainer_launch(launched)
    terminate_production_apptainer_launch(launched)

    assert process.terminated is True
    assert process.killed is False
