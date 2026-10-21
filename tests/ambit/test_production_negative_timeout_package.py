from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_negative_timeout_package as package_module
from src.ambit.production_negative_timeout_package import (
    ProductionNegativeTimeoutPackageError,
    materialize_production_negative_timeout_package,
    verify_production_negative_timeout_package,
)
from src.ambit.schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff
from src.ambit.schemas.production_workload_barrier import derive_command_argv_sha256
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.json_production_slurm_terminal import (
    write_production_slurm_terminal_handoff,
)
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_release,
    write_production_workload_ready,
    write_production_workload_release,
)
from src.ambit.storage.json_production_workload_execution import (
    write_production_workload_execution_observation,
)

from .test_production_sensor_bundle_terminal import _manifest, _plan, _ready, _release


def _arrange(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "coordination"
    terminal = root / "terminal"
    terminal.mkdir(parents=True, mode=0o700)
    workload = tmp_path / "ambit-production-qualification-workload-v01"
    workload.write_bytes(b"timeout workload\n")
    workload.chmod(0o555)
    command = (
        str(workload),
        "53001",
        "43001",
        "/nfshome/evidence/truth.json",
        "--hold-after-truth",
    )
    original_ready = _ready()
    original_release = _release(original_ready, _manifest(_plan()))
    ready = replace(
        original_ready,
        command_argv_sha256=derive_command_argv_sha256(command),
    )
    release = replace(
        original_release,
        command_argv=command,
        command_argv_sha256=derive_command_argv_sha256(command),
    )
    write_production_workload_ready(root / "workload-ready.json", ready)
    write_production_workload_release(root / "workload-release.json", release)
    release_sha256 = hashlib.sha256(
        encode_production_workload_release(release)
    ).hexdigest()
    execution = ProductionWorkloadExecutionObservation(
        run_id=release.run_id,
        workload_release_sha256=release_sha256,
        observed_at_utc=release.created_at_utc + timedelta(seconds=7),
        termination=ProductionWorkloadTermination.TIMED_OUT,
        exit_code=None,
        reason_code="workload-timeout",
    )
    execution_path = terminal / "workload-execution.json"
    write_production_workload_execution_observation(execution_path, execution)
    write_production_slurm_terminal_handoff(
        terminal / "slurm-handoff",
        ProductionSlurmTerminalHandoff(
            run_id=release.run_id,
            created_at_utc=execution.observed_at_utc + timedelta(seconds=1),
            job_id=ready.subject.job_id,
            step_id=ready.subject.step_id,
            subject_sha256=release.subject_sha256,
            workload_release_sha256=release_sha256,
            workload_execution_sha256=hashlib.sha256(execution_path.read_bytes()).hexdigest(),
            slurm_precondition_sha256="a" * 64,
            compatibility_manifest_sha256=release.compatibility_manifest_sha256,
        ),
    )
    for name in ("process-lifecycle", "filesystem", "network-service", "apptainer"):
        directory = terminal / name
        directory.mkdir(mode=0o700)
        (directory / "marker").write_bytes(name.encode("ascii"))
    return root, workload


def _patch_channel_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    run_id = _ready().run_id

    def channel(path: Path):
        return SimpleNamespace(
            run_id=run_id,
            disposition=SensorTerminalDisposition.COLLECTED,
            lost_record_count=0,
            event_count=len(path.name),
        )

    monkeypatch.setattr(package_module, "verify_process_channel_capture", channel)
    monkeypatch.setattr(package_module, "verify_filesystem_channel_capture", channel)
    monkeypatch.setattr(package_module, "verify_network_channel_capture", channel)
    monkeypatch.setattr(
        package_module,
        "verify_production_apptainer_capture",
        lambda path: SimpleNamespace(
            run_id=run_id,
            workload_termination=ProductionWorkloadTermination.TIMED_OUT,
            outcome=SimpleNamespace(disposition=SensorTerminalDisposition.COLLECTED),
        ),
    )


def test_materializes_and_replays_complete_n06_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, workload = _arrange(tmp_path)
    _patch_channel_replay(monkeypatch)
    destination = tmp_path / "n06-package"
    verifier = Path(package_module.__file__).resolve()

    created = materialize_production_negative_timeout_package(
        coordination_root=root,
        workload_path=workload,
        workload_sha256=hashlib.sha256(workload.read_bytes()).hexdigest(),
        workload_timeout_seconds=7,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_timeout_package(
        destination, verifier_path=verifier
    )

    assert created == replayed
    assert created.result.cell.value == "n06-workload-timeout"
    assert created.result.observed_outcome.value == "timeout-with-recoverable-finalization"
    assert created.source.workload_timeout_seconds == 7
    assert (destination / "SHA256SUMS").is_file()


def test_replay_rejects_timeout_evidence_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, workload = _arrange(tmp_path)
    _patch_channel_replay(monkeypatch)
    destination = tmp_path / "n06-package"
    verifier = Path(package_module.__file__).resolve()
    materialize_production_negative_timeout_package(
        coordination_root=root,
        workload_path=workload,
        workload_sha256=hashlib.sha256(workload.read_bytes()).hexdigest(),
        workload_timeout_seconds=7,
        verifier_path=verifier,
        destination=destination,
    )
    evidence = destination / "source" / "timeout-evidence.json"
    evidence.chmod(0o600)
    evidence.write_bytes(evidence.read_bytes().replace(b'"job_id":14159', b'"job_id":14160'))

    with pytest.raises(ProductionNegativeTimeoutPackageError):
        verify_production_negative_timeout_package(destination, verifier_path=verifier)


def test_replay_rejects_changed_loaded_verifier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, workload = _arrange(tmp_path)
    _patch_channel_replay(monkeypatch)
    destination = tmp_path / "n06-package"
    verifier = Path(package_module.__file__).resolve()
    materialize_production_negative_timeout_package(
        coordination_root=root,
        workload_path=workload,
        workload_sha256=hashlib.sha256(workload.read_bytes()).hexdigest(),
        workload_timeout_seconds=7,
        verifier_path=verifier,
        destination=destination,
    )
    changed = tmp_path / "changed.py"
    changed.write_bytes(verifier.read_bytes() + b"\n# changed\n")

    with pytest.raises(ProductionNegativeTimeoutPackageError, match="loaded implementation"):
        verify_production_negative_timeout_package(destination, verifier_path=changed)


def test_refuses_existing_final_or_partial_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, workload = _arrange(tmp_path)
    _patch_channel_replay(monkeypatch)
    destination = tmp_path / "n06-package"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_negative_timeout_package(
            coordination_root=root,
            workload_path=workload,
            workload_sha256=hashlib.sha256(workload.read_bytes()).hexdigest(),
            workload_timeout_seconds=7,
            verifier_path=Path(package_module.__file__).resolve(),
            destination=destination,
        )
