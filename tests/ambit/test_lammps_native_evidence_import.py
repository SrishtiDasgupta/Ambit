from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.ambit.lammps_native_evidence_import import (
    LammpsNativeEvidenceImportError,
    create_lammps_native_evidence_import,
    verify_lammps_native_evidence_import,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    encode_production_native_run_binding,
    encode_production_native_run_plan,
)


RUN_ID = "lammps-deterministic-controller-qualification-20261102-007-nominal"
NODES = ("white-lion-node1", "white-lion-node2")


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(0o400)


def _node_package(root: Path, node: str) -> str:
    package = root / "job_14428/step_0/node-packages" / node
    package.mkdir(mode=0o700, parents=True)
    files: dict[str, bytes] = {
        "plan.json": _canonical({"run_id": RUN_ID}),
        "registration.json": _canonical({"run_id": RUN_ID, "node_name": node}),
        "terminal.json": _canonical({"run_id": RUN_ID, "node_name": node}),
    }
    preconditions = []
    for channel in SensorChannel:
        payload = _canonical(
            {
                "channel": channel.value,
                "schema_version": "ambit.test-channel-precondition/v0.1",
                "verification": "pass",
            }
        )
        files[f"preconditions/{channel.value}.json"] = payload
        preconditions.append(
            {
                "channel": channel.value,
                "path": f"/opt/ambit/preconditions/{channel.value}.json",
                "sha256": _sha(payload),
            }
        )
    streams = []
    for channel in tuple(SensorChannel)[:3]:
        event = (channel.value + "\n").encode()
        stream_manifest = _canonical(
            {
                "files": [
                    {
                        "name": "events.raw",
                        "sha256": _sha(event),
                        "size_bytes": len(event),
                    }
                ],
                "run_id": RUN_ID,
            }
        )
        files[f"streams/{channel.value}/manifest.json"] = stream_manifest
        files[f"streams/{channel.value}/events.raw"] = event
        streams.append(
            {
                "channel": channel.value,
                "collector_exit_codes": [0],
                "manifest_sha256": _sha(stream_manifest),
                "output_directory": f"/var/lib/ambit/{node}/{channel.value}",
            }
        )
    node_manifest = _canonical(
        {
            "channel_preconditions": preconditions,
            "event_streams": streams,
            "failure_codes": [],
            "job_id": 14428,
            "node_name": node,
            "run_id": RUN_ID,
            "schema_version": "ambit.production-distributed-node-evidence/v0.1",
        }
    )
    outcome = _canonical(
        {
            "evidence_manifest_sha256": _sha(node_manifest),
            "failure_codes": [],
            "qualified": True,
        }
    )
    files["seal/node-evidence-manifest.json"] = node_manifest
    files["seal/node-sensor-outcome.json"] = outcome
    for name, payload in files.items():
        _write(package / name, payload)
    bindings = [
        {"path": name, "sha256": _sha(payload), "size_bytes": len(payload)}
        for name, payload in sorted(files.items())
    ]
    manifest = _canonical(
        {
            "files": bindings,
            "job_id": 14428,
            "node_name": node,
            "run_id": RUN_ID,
            "schema_version": "ambit.production-native-node-evidence-transfer/v0.1",
            "step_number": 0,
        }
    )
    _write(package / "transfer-manifest.json", manifest)
    _write(
        package / "transfer-receipt.json",
        _canonical(
            {
                "completed_at_utc": "2026-11-02T00:00:01.000000Z",
                "file_count": len(bindings),
                "job_id": 14428,
                "manifest_sha256": _sha(manifest),
                "node_name": node,
                "run_id": RUN_ID,
                "schema_version": (
                    "ambit.production-native-node-evidence-transfer-receipt/v0.1"
                ),
                "started_at_utc": "2026-11-02T00:00:00.000000Z",
                "step_number": 0,
                "total_bytes": sum(item["size_bytes"] for item in bindings),
                "transfer_duration_ns": 1,
            }
        ),
    )
    return _sha(manifest)


def _source(tmp_path: Path) -> tuple[Path, tuple[tuple[str, str], ...]]:
    root = tmp_path / "native-launch-evidence"
    root.mkdir(mode=0o700)
    manifests = tuple((node, _node_package(root, node)) for node in NODES)
    return root, manifests


def _compatibility(tmp_path: Path) -> Path:
    path = tmp_path / "compatibility-manifest.json"
    path.write_bytes(
        _canonical(
            {"compatibility_epoch_id": "compatibility-sha256:" + "a" * 64}
        )
    )
    return path


def _preregistration(tmp_path: Path) -> tuple[Path, Path, Path, str]:
    contract = Path("deploy/ansible/lammps_task_authority_contract_v01.json")
    contract_payload = contract.read_bytes()
    contract_copy = tmp_path / "task-authority-contract.json"
    _write(contract_copy, contract_payload)
    contract_sha256 = _sha(contract_payload)
    created = datetime(2026, 11, 2, tzinfo=timezone.utc)
    plan = ProductionNativeRunPlan(
        schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
        run_id=RUN_ID,
        cluster_name="white-lion",
        execution_uid=39200065,
        task_id="task:lammps-lj-recovery:v2",
        task_contract_sha256="a" * 64,
        task_authority_contract_sha256=contract_sha256,
        created_at_utc=created,
        expires_at_utc=created + timedelta(hours=1),
        attempts=(
            ProductionNativeRunAttempt(
                ordinal=1,
                nodes=2,
                mpi_ranks=4,
                cpus_per_task=1,
                memory_mib=1024,
                time_limit_seconds=300,
                max_workload_steps=2,
            ),
        ),
    )
    binding = ProductionNativeRunBinding(
        run_id=RUN_ID,
        attempt_ordinal=1,
        cluster_name="white-lion",
        job_id=14428,
        step_number=0,
        execution_uid=39200065,
        allocated_nodes=NODES,
        expected_task_count=4,
    )
    plan_path = tmp_path / "native-run-plan.json"
    binding_path = tmp_path / "native-run-binding.json"
    _write(plan_path, encode_production_native_run_plan(plan))
    _write(binding_path, encode_production_native_run_binding(binding))
    return plan_path, binding_path, contract_copy, contract_sha256


def _create(
    *,
    tmp_path: Path,
    destination: Path,
    root: Path,
    manifests: tuple[tuple[str, str], ...],
    compatibility: Path,
) -> dict[str, object]:
    plan, binding, contract, contract_sha256 = _preregistration(tmp_path)
    return create_lammps_native_evidence_import(
        destination=destination,
        source_root=root,
        run_id=RUN_ID,
        job_id=14428,
        step_number=0,
        expected_node_manifests=manifests,
        compatibility_manifest=compatibility,
        expected_compatibility_sha256=_sha(compatibility.read_bytes()),
        run_plan=plan,
        run_binding=binding,
        task_authority_contract=contract,
        expected_task_authority_contract_sha256=contract_sha256,
        trusted_uid=root.stat().st_uid,
    )


def test_import_preserves_and_replays_exact_native_sources(tmp_path: Path) -> None:
    root, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)
    destination = tmp_path / "import"
    created = _create(
        tmp_path=tmp_path,
        destination=destination,
        root=root,
        manifests=manifests,
        compatibility=compatibility,
    )
    replayed = verify_lammps_native_evidence_import(destination)

    assert created == replayed
    assert created["status"] == (
        "native-evidence-imported-authority-preregistered-not-measured"
    )
    assert created["task_authority_contract_sha256"] == _sha(
        (destination / "task-authority-contract.json").read_bytes()
    )
    assert created["event_stream_channels"] == [
        "process-lifecycle",
        "filesystem",
        "network-service",
    ]
    assert created["precondition_channels"] == [item.value for item in SensorChannel]
    assert created["node_count"] == 2
    assert (
        destination
        / "nodes/white-lion-node1/streams/process-lifecycle/events.raw"
    ).is_file()


def test_import_rejects_changed_source(tmp_path: Path) -> None:
    root, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)
    changed = (
        root
        / "job_14428/step_0/node-packages/white-lion-node1"
        / "streams/process-lifecycle/events.raw"
    )
    changed.chmod(0o600)
    changed.write_bytes(b"changed\n")
    changed.chmod(0o400)
    with pytest.raises(LammpsNativeEvidenceImportError, match="source replay failed"):
        _create(
            tmp_path=tmp_path,
            destination=tmp_path / "changed",
            root=root,
            manifests=manifests,
            compatibility=compatibility,
        )


def test_import_refuses_wrong_manifest_selector(tmp_path: Path) -> None:
    root, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)
    wrong = ((manifests[0][0], "f" * 64), manifests[1])
    with pytest.raises(LammpsNativeEvidenceImportError, match="selector disagrees"):
        _create(
            tmp_path=tmp_path,
            destination=tmp_path / "wrong",
            root=root,
            manifests=wrong,
            compatibility=compatibility,
        )


def test_import_refuses_evidence_without_preregistered_authority(
    tmp_path: Path,
) -> None:
    root, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)

    with pytest.raises(
        LammpsNativeEvidenceImportError,
        match="preregistered authority contract binding is required",
    ):
        create_lammps_native_evidence_import(
            destination=tmp_path / "unbound",
            source_root=root,
            run_id=RUN_ID,
            job_id=14428,
            step_number=0,
            expected_node_manifests=manifests,
            compatibility_manifest=compatibility,
            expected_compatibility_sha256=_sha(compatibility.read_bytes()),
            trusted_uid=root.stat().st_uid,
        )
