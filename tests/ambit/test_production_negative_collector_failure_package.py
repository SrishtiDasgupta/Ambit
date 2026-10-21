from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_negative_collector_failure_package as package_module
from src.ambit.network_channel_runtime import (
    NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
    NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
)
from src.ambit.production_negative_collector_failure_linux import (
    PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01,
)
from src.ambit.production_negative_collector_failure_package import (
    ProductionNegativeCollectorFailurePackageError,
    materialize_production_negative_collector_failure_package,
    verify_production_negative_collector_failure_package,
)
from src.ambit.schemas.production_slurm_terminal import ProductionSlurmTerminalHandoff
from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadTermination,
)
from src.ambit.schemas.sensor_bundle import SensorTerminalDisposition
from src.ambit.storage.json_production_slurm_terminal import write_production_slurm_terminal_handoff
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_release,
    write_production_workload_ready,
    write_production_workload_release,
)
from src.ambit.storage.json_production_workload_execution import write_production_workload_execution_observation

from .test_production_sensor_bundle_terminal import _manifest, _plan, _ready, _release


def _canonical(value: object) -> bytes:
    return (json.dumps(value, separators=(",", ":"), sort_keys=True) + "\n").encode()


def _arrange(tmp_path: Path) -> Path:
    root = tmp_path / "coordination"
    terminal = root / "terminal"
    runtime = root / "runtime"
    terminal.mkdir(parents=True, mode=0o700)
    runtime.mkdir(mode=0o700)
    ready = _ready()
    release = _release(ready, _manifest(_plan()))
    write_production_workload_ready(root / "workload-ready.json", ready)
    write_production_workload_release(root / "workload-release.json", release)
    release_sha = hashlib.sha256(encode_production_workload_release(release)).hexdigest()
    execution = ProductionWorkloadExecutionObservation(
        run_id=release.run_id,
        workload_release_sha256=release_sha,
        observed_at_utc=release.created_at_utc + timedelta(seconds=2),
        termination=ProductionWorkloadTermination.EXITED,
        exit_code=0,
        reason_code=None,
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
            workload_release_sha256=release_sha,
            workload_execution_sha256=hashlib.sha256(execution_path.read_bytes()).hexdigest(),
            slurm_precondition_sha256="a" * 64,
            compatibility_manifest_sha256=release.compatibility_manifest_sha256,
        ),
    )
    for name in ("process-lifecycle", "filesystem", "apptainer"):
        directory = terminal / name
        directory.mkdir(mode=0o700)
        (directory / "marker").write_bytes(name.encode())
    failure = runtime / "network-service"
    failure.mkdir(mode=0o700)
    failure_payload = _canonical({
        "schema_version": NETWORK_CHANNEL_RUNTIME_FAILURE_SCHEMA_V01,
        "run_id": release.run_id,
        "failure_code": "collector-exit-invalid",
        "failed_role": "socket-lifecycle-transfer",
        "detail": "collector exit status -9",
    })
    (failure / "runtime-failure.json").write_bytes(failure_payload)
    manifest = _canonical({
        "schema_version": NETWORK_CHANNEL_RUNTIME_FAILURE_MANIFEST_SCHEMA_V01,
        "run_id": release.run_id,
        "files": [{
            "name": "runtime-failure.json",
            "sha256": hashlib.sha256(failure_payload).hexdigest(),
            "size_bytes": len(failure_payload),
        }],
    })
    (failure / "runtime-failure-manifest.json").write_bytes(manifest)
    (root / "negative-collector-terminal-failure.json").write_bytes(_canonical({
        "schema_version": PRODUCTION_NEGATIVE_COLLECTOR_FAILURE_INJECTION_SCHEMA_V01,
        "run_id": release.run_id,
        "channel": "network-service",
        "collector_role": "socket-lifecycle-transfer",
        "collector_pid": 44123,
        "collector_process_start_ticks": 123456,
        "signal": 9,
    }))
    return root


def _patch_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    run_id = _ready().run_id
    channel = lambda path: SimpleNamespace(run_id=run_id, disposition=SensorTerminalDisposition.COLLECTED, lost_record_count=0, event_count=len(path.name))
    monkeypatch.setattr(package_module, "verify_process_channel_capture", channel)
    monkeypatch.setattr(package_module, "verify_filesystem_channel_capture", channel)
    monkeypatch.setattr(package_module, "verify_production_apptainer_capture", lambda path: SimpleNamespace(
        run_id=run_id,
        workload_termination=ProductionWorkloadTermination.EXITED,
        outcome=SimpleNamespace(disposition=SensorTerminalDisposition.COLLECTED),
    ))


def test_materializes_and_replays_complete_n07_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _arrange(tmp_path)
    _patch_replay(monkeypatch)
    verifier = Path(package_module.__file__).resolve()
    destination = tmp_path / "n07-package"
    created = materialize_production_negative_collector_failure_package(
        coordination_root=root,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_collector_failure_package(destination, verifier_path=verifier)
    assert created == replayed
    assert created.result.cell.value == "n07-collector-terminal-failure"
    assert created.result.source.value == "native-platform"
    assert created.result.observed_outcome.value == "trace-unqualified-independent-finalization"
    assert created.source.failed_role == "socket-lifecycle-transfer"
    assert created.source.collector_pid == 44123


def test_replay_rejects_failure_evidence_tampering(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _arrange(tmp_path)
    _patch_replay(monkeypatch)
    verifier = Path(package_module.__file__).resolve()
    destination = tmp_path / "n07-package"
    materialize_production_negative_collector_failure_package(coordination_root=root, verifier_path=verifier, destination=destination)
    evidence = destination / "source" / "collector-failure-evidence.json"
    evidence.chmod(0o600)
    evidence.write_bytes(evidence.read_bytes().replace(b'"collector_pid":44123', b'"collector_pid":44124'))
    with pytest.raises(ProductionNegativeCollectorFailurePackageError):
        verify_production_negative_collector_failure_package(destination, verifier_path=verifier)


def test_refuses_existing_destination(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _arrange(tmp_path)
    _patch_replay(monkeypatch)
    destination = tmp_path / "n07-package"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_collector_failure_package(
            coordination_root=root,
            verifier_path=Path(package_module.__file__).resolve(),
            destination=destination,
        )
