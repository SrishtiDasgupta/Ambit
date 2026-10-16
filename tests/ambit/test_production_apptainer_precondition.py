from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path, PurePosixPath

import pytest

from src.ambit.apptainer_channel_qualification_binding import (
    apptainer_channel_configuration_v01,
)
from src.ambit.production_apptainer_precondition import (
    ProductionApptainerPreconditionActivation,
    ProductionApptainerPreconditionError,
    ProductionApptainerPreconditionVerifier,
    ProductionApptainerProcessObservation,
    ProductionApptainerRuntimeObservation,
    observe_production_apptainer_runtime,
)
from src.ambit.production_workload_release_coordinator import (
    ProductionPreconditionVerificationContext,
)
from src.ambit.schemas.production_channel_precondition import (
    ProductionChannelPreconditionKind,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.storage.json_compatibility_manifest import (
    encode_compatibility_manifest,
)
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from tests.ambit.test_production_workload_release_coordinator import (
    COMMAND,
    NOW,
    manifest,
    ready,
)


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def implementation() -> bytes:
    return canonical(
        {
            "schema_version": "test.apptainer-implementation/v0.1",
            "identity": {"identifier": "apptainer", "version": "0.1"},
            "components": [{"role": "capture-materializer", "sha256": "a" * 64}],
        }
    )


def observation(*, gate_namespace: int = 500, launcher_namespace: int = 400):
    subject = ready().subject
    return ProductionApptainerRuntimeObservation(
        processes=(
            ProductionApptainerProcessObservation(
                pid=subject.pid,
                parent_pid=700,
                process_start_ticks=subject.process_start_ticks,
                executable_sha256=subject.executable_sha256,
                executable_target="/opt/ambit/bin/ambit-production-gate-v01",
            ),
            ProductionApptainerProcessObservation(
                pid=700,
                parent_pid=1,
                process_start_ticks=900,
                executable_sha256="7" * 64,
                executable_target="/usr/libexec/apptainer/bin/starter-suid",
            ),
        ),
        gate_mount_namespace_inode=gate_namespace,
        launcher_mount_namespace_inode=launcher_namespace,
        gate_mountinfo=b"24 1 7:0 / / ro - squashfs /dev/loop0 ro\n",
    )


def arrange(tmp_path: Path, observed: ProductionApptainerRuntimeObservation):
    controls = tmp_path / "controls" / "apptainer"
    controls.mkdir(parents=True)
    configuration = apptainer_channel_configuration_v01()
    implementation_payload = implementation()
    controls.joinpath("configuration.json").write_bytes(configuration)
    controls.joinpath("implementation.json").write_bytes(implementation_payload)
    binary = tmp_path / "bin" / "apptainer"
    binary.parent.mkdir()
    binary.write_bytes(b"apptainer-test-binary\n")
    binary.chmod(0o700)
    sif = tmp_path / "image.sif"
    sif.write_bytes(b"test-sif-image\n")
    barrier = tmp_path / "barrier"
    barrier.mkdir()
    compatibility = manifest()
    compatibility = replace(
        compatibility,
        channels=tuple(
            replace(
                item,
                configuration_sha256=hashlib.sha256(configuration).hexdigest(),
                implementation_sha256=hashlib.sha256(implementation_payload).hexdigest(),
            )
            if item.channel is SensorChannel.APPTAINER
            else item
            for item in compatibility.channels
        ),
    )
    context_ready = replace(ready(), sif_sha256=hashlib.sha256(sif.read_bytes()).hexdigest())
    context = ProductionPreconditionVerificationContext(
        coordination_root=tmp_path,
        ready=context_ready,
        subject_sha256=production_runtime_subject_sha256(context_ready.subject),
        compatibility_manifest=compatibility,
        compatibility_manifest_sha256=hashlib.sha256(
            encode_compatibility_manifest(compatibility)
        ).hexdigest(),
    )
    activation = ProductionApptainerPreconditionActivation(
        live_relative_path="live/apptainer",
        configuration_relative_path="controls/apptainer/configuration.json",
        implementation_manifest_relative_path="controls/apptainer/implementation.json",
        apptainer_path=binary,
        apptainer_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        sif_path=sif,
        sif_sha256=hashlib.sha256(sif.read_bytes()).hexdigest(),
        barrier_root=barrier,
        gate_path=Path("/opt/ambit/bin/ambit-production-gate-v01"),
        gate_sha256=ready().subject.executable_sha256,
        launcher_pid=700,
        launcher_process_start_ticks=900,
        runtime_options=("--cleanenv", "--containall"),
        launch_argv=(
            str(binary),
            "exec",
            "--cleanenv",
            "--containall",
            str(sif),
            "/opt/ambit/bin/ambit-production-gate-v01",
            "--coordination-root",
            str(barrier),
            "--run-id",
            context_ready.run_id,
            "--nonce",
            context_ready.nonce,
            "--cluster-name",
            context_ready.subject.cluster_name,
            "--sif-path",
            str(sif),
            "--sif-sha256",
            context_ready.sif_sha256,
            "--",
            *COMMAND,
        ),
    )
    verifier = ProductionApptainerPreconditionVerifier(
        activation=activation,
        implementation_sha256="f" * 64,
        observer=lambda subject, launcher_pid, launcher_start: observed,
        clock=lambda: NOW,
    )
    return verifier, context


def test_apptainer_precondition_binds_live_launcher_chain_and_namespace(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path, observation())

    receipt = verifier.verify(context)

    assert receipt.channel is SensorChannel.APPTAINER
    assert receipt.kind is ProductionChannelPreconditionKind.INVOCATION_OBSERVED
    assert receipt.subject_sha256 == context.subject_sha256
    assert {item.relative_path for item in receipt.artifacts} >= {
        "live/apptainer/active-observation.json",
        "live/apptainer/gate-mountinfo.txt",
        "live/apptainer/launch-plan.json",
    }


def test_apptainer_precondition_rejects_same_host_mount_namespace(tmp_path: Path) -> None:
    verifier, context = arrange(
        tmp_path,
        observation(gate_namespace=400, launcher_namespace=400),
    )

    with pytest.raises(ProductionApptainerPreconditionError, match="namespace"):
        verifier.verify(context)


def test_apptainer_precondition_rejects_launcher_lifetime_substitution(tmp_path: Path) -> None:
    observed = observation()
    observed = replace(
        observed,
        processes=(observed.processes[0], replace(observed.processes[1], process_start_ticks=901)),
    )
    verifier, context = arrange(tmp_path, observed)

    with pytest.raises(ProductionApptainerPreconditionError, match="launcher"):
        verifier.verify(context)


def test_apptainer_precondition_rejects_sif_substitution(tmp_path: Path) -> None:
    verifier, context = arrange(tmp_path, observation())
    verifier.activation.sif_path.write_bytes(b"changed-sif\n")

    with pytest.raises(ProductionApptainerPreconditionError, match="SIF"):
        verifier.verify(context)


def test_apptainer_precondition_rejects_released_command_substitution(
    tmp_path: Path,
) -> None:
    verifier, context = arrange(tmp_path, observation())
    activation = replace(
        verifier.activation,
        launch_argv=(*verifier.activation.launch_argv[:-1], "/other/input.csv"),
    )
    verifier = replace(verifier, activation=activation)

    with pytest.raises(ProductionApptainerPreconditionError, match="launch argv"):
        verifier.verify(context)


def process_stat(pid: int, parent_pid: int, start_ticks: int) -> str:
    fields = ["S", str(parent_pid), *(["0"] * 17), str(start_ticks), *(["0"] * 5)]
    return f"{pid} (process) {' '.join(fields)}\n"


def test_linux_observer_proves_exact_gate_to_launcher_chain(tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    gate_pid = 1234
    launcher_pid = 700
    gate = proc / str(gate_pid)
    launcher = proc / str(launcher_pid)
    gate.joinpath("ns").mkdir(parents=True)
    launcher.joinpath("ns").mkdir(parents=True)
    gate.joinpath("stat").write_text(process_stat(gate_pid, launcher_pid, 4242))
    launcher.joinpath("stat").write_text(process_stat(launcher_pid, 1, 900))
    gate.joinpath("status").write_text(
        f"Name:\tgate\nPid:\t{gate_pid}\nTgid:\t{gate_pid}\n"
    )
    cgroup_path = "/system.slice/slurmstepd.scope/job_14156/step_0/user/task_0"
    gate.joinpath("cgroup").write_text(f"0::{cgroup_path}\n")
    cgroup = tmp_path / "cgroup"
    cgroup_dir = cgroup.joinpath(*PurePosixPath(cgroup_path).parts[1:])
    cgroup_dir.mkdir(parents=True)
    gate_binary = tmp_path / "gate"
    launcher_binary = tmp_path / "starter-suid"
    gate_binary.write_bytes(b"gate")
    launcher_binary.write_bytes(b"starter")
    gate.joinpath("exe").symlink_to(gate_binary)
    launcher.joinpath("exe").symlink_to(launcher_binary)
    gate.joinpath("ns/mnt").symlink_to("mnt:[500]")
    launcher.joinpath("ns/mnt").symlink_to("mnt:[400]")
    gate.joinpath("mountinfo").write_bytes(
        b"24 1 7:0 / / ro - squashfs /dev/loop0 ro\n"
    )
    boot_id = tmp_path / "boot_id"
    boot_id.write_text("292742ba-1227-4ef5-972e-12856c2032cd\n")
    subject = ProductionRuntimeSubject(
        run_id="production-lifecycle-20261015-001",
        cluster_name="white-lion",
        job_id=14156,
        step_id="14156.0",
        node_name="white-lion-node3",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        pid=gate_pid,
        tgid=gate_pid,
        process_start_ticks=4242,
        cgroup_path=cgroup_path,
        cgroup_id=cgroup_dir.stat().st_ino,
        executable_sha256=hashlib.sha256(b"gate").hexdigest(),
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            tgid=gate_pid,
            process_start_ticks=4242,
        ),
    )

    result = observe_production_apptainer_runtime(
        subject,
        launcher_pid,
        900,
        proc_root=proc,
        cgroup_root=cgroup,
        boot_id_path=boot_id,
    )

    assert tuple(item.pid for item in result.processes) == (gate_pid, launcher_pid)
    assert result.gate_mount_namespace_inode == 500
    assert result.launcher_mount_namespace_inode == 400
