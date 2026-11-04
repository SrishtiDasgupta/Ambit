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
from src.ambit.schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
)
from src.ambit.storage.json_production_runtime_subject import (
    encode_production_runtime_subject,
)
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    ProductionNativeRunAttempt,
    ProductionNativeRunBinding,
    ProductionNativeRunPlan,
    encode_production_native_run_binding,
    encode_production_native_run_plan,
)
from src.ambit.production_native_apptainer_observation import (
    ProductionNativeApptainerInvocation,
    encode_production_native_apptainer_invocation,
)


RUN_ID = "lammps-deterministic-controller-qualification-20261102-007-nominal"
NODES = ("white-lion-node1", "white-lion-node2")
WORKLOAD_ARGV = ("/opt/ambit/lmp", "-in", "/input.lammps")
WORKLOAD_ARGV_SHA256 = hashlib.sha256(
    (json.dumps(list(WORKLOAD_ARGV), separators=(",", ":")) + "\n").encode()
).hexdigest()
RESTART_ARGV_SHA256 = "f" * 64


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_bytes(payload)
    path.chmod(0o400)


def _node_package(
    root: Path, node: str, *, rank_network: bool = False,
    snapshots: bool = False, invocations: bool = False,
) -> str:
    package = root / "job_14428/step_0/node-packages" / node
    package.mkdir(mode=0o700, parents=True)
    files: dict[str, bytes] = {
        "plan.json": _canonical({"run_id": RUN_ID}),
        "registration.json": _canonical({"run_id": RUN_ID, "node_name": node}),
        "terminal.json": _canonical({"run_id": RUN_ID, "node_name": node}),
    }
    for local_task_id in (0, 1):
        node_number = int(node.removeprefix("white-lion-node"))
        pid = 2000 + node_number * 10 + local_task_id
        start_ticks = 3000 + node_number * 10 + local_task_id
        boot_id = f"11111111-2222-4333-8444-{node_number:012d}"
        lifetime = derive_process_lifetime_identity(
            boot_id=boot_id,
            tgid=pid,
            process_start_ticks=start_ticks,
        )
        subject = ProductionRuntimeSubject(
            run_id=RUN_ID,
            cluster_name="white-lion",
            job_id=14428,
            step_id="14428.0",
            node_name=node,
            boot_id=boot_id,
            pid=pid,
            tgid=pid,
            process_start_ticks=start_ticks,
            cgroup_path="/sys/fs/cgroup/slurm/job_14428/step_0",
            cgroup_id=4000 + node_number,
            executable_sha256="f" * 64,
            process_lifetime_identity=lifetime,
        )
        fork = ProductionSlurmTaskForkObservation(
            run_id=RUN_ID,
            job_id=14428,
            step_id="14428.0",
            node_name=node,
            local_task_id=local_task_id,
            task_pid=pid,
            boot_id=boot_id,
            process_start_ticks=start_ticks,
            step_cgroup_path=subject.cgroup_path,
            step_cgroup_id=subject.cgroup_id,
            process_lifetime_identity_sha256=hashlib.sha256(
                lifetime.encode("ascii")
            ).hexdigest(),
            observed_at_utc=datetime(2026, 11, 2, tzinfo=timezone.utc),
        )
        files[f"subjects/{node}.{local_task_id}.json"] = (
            encode_production_runtime_subject(subject)
        )
        files[f"forks/{node}.{local_task_id}.json"] = (
            encode_production_distributed_slurm_launch_record(fork)
        )
        if invocations:
            global_task_id = (node_number - 1) * 2 + local_task_id
            job_argv = (
                "/usr/bin/apptainer", "exec", "--bind", "/input:/input:ro",
                "--pwd", "/work", "/images/lammps.sif", *WORKLOAD_ARGV,
            )
            observation = ProductionNativeApptainerInvocation(
                run_id=RUN_ID,
                cluster_name="white-lion",
                job_id=14428,
                step_number=0,
                node_name=node,
                global_task_id=global_task_id,
                local_task_id=local_task_id,
                task_pid=pid,
                job_argv=job_argv,
                job_argv_sha256=_sha(
                    (json.dumps(list(job_argv), separators=(",", ":")) + "\n").encode()
                ),
                apptainer_path="/usr/bin/apptainer",
                apptainer_sha256="d" * 64,
                image_path="/images/lammps.sif",
                image_sha256="b" * 64,
                workload_argv=WORKLOAD_ARGV,
                workload_argv_sha256=WORKLOAD_ARGV_SHA256,
                observed_at_utc=datetime(2026, 11, 2, tzinfo=timezone.utc),
            )
            files[f"invocations/{node}.{local_task_id}.json"] = (
                encode_production_native_apptainer_invocation(observation)
            )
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
    for channel in tuple(SensorChannel)[:2]:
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
    network_ranks = (0, 1) if rank_network else (None,)
    for local_task_id in network_ranks:
        event = b"network-service\n"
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
        suffix = (
            f"/rank-{local_task_id}" if local_task_id is not None else ""
        )
        stream_root = f"streams/network-service{suffix}"
        files[f"{stream_root}/manifest.json"] = stream_manifest
        files[f"{stream_root}/events.raw"] = event
        binding = {
            "channel": "network-service",
            "collector_exit_codes": [0, 0, 0],
            "manifest_sha256": _sha(stream_manifest),
            "output_directory": f"/var/lib/ambit/{node}/network-service{suffix}",
        }
        if local_task_id is not None:
            binding["local_task_id"] = local_task_id
        streams.append(binding)
    node_document = {
            "channel_preconditions": preconditions,
            "event_streams": streams,
            "failure_codes": [],
            "job_id": 14428,
            "node_name": node,
            "run_id": RUN_ID,
            "schema_version": (
                "ambit.production-distributed-node-evidence/v0.4"
                if invocations
                else "ambit.production-distributed-node-evidence/v0.3"
                if snapshots
                else (
                    "ambit.production-distributed-node-evidence/v0.2"
                    if rank_network
                    else "ambit.production-distributed-node-evidence/v0.1"
                )
            ),
        }
    if snapshots:
        observations = []
        for channel in ("credential-context", "device-accelerator"):
            payload = _canonical({"channel": channel, "verification": "pass"})
            sums = f"{_sha(payload)}  observation.json\n".encode()
            files[f"snapshots/{channel}/observation.json"] = payload
            files[f"snapshots/{channel}/SHA256SUMS"] = sums
            observations.append({
                "channel": channel,
                "package_directory": f"/var/lib/ambit/{node}/{channel}",
                "manifest_sha256": _sha(sums),
            })
        node_document["snapshot_observations"] = observations
    if invocations:
        node_document["invocation_observations"] = [
            {
                "apptainer_sha256": "d" * 64,
                "global_task_id": (int(node.removeprefix("white-lion-node")) - 1) * 2
                + local_task_id,
                "image_sha256": "b" * 64,
                "local_task_id": local_task_id,
                "path": f"/var/lib/ambit/{node}/invocations/{local_task_id}.json",
                "sha256": _sha(files[f"invocations/{node}.{local_task_id}.json"]),
                "task_pid": 2000
                + int(node.removeprefix("white-lion-node")) * 10
                + local_task_id,
                "workload_argv_sha256": WORKLOAD_ARGV_SHA256,
            }
            for local_task_id in (0, 1)
        ]
    node_manifest = _canonical(node_document)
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
            "schema_version": "ambit.production-native-node-evidence-transfer/v0.2",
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


def _source(
    tmp_path: Path, *, rank_network: bool = False, snapshots: bool = False,
    invocations: bool = False,
) -> tuple[Path, tuple[tuple[str, str], ...]]:
    root = tmp_path / "native-launch-evidence"
    root.mkdir(mode=0o700)
    manifests = tuple(
        (
            node,
            _node_package(
                root, node, rank_network=rank_network, snapshots=snapshots,
                invocations=invocations,
            ),
        )
        for node in NODES
    )
    return root, manifests


def _compatibility(tmp_path: Path) -> Path:
    path = tmp_path / "compatibility-manifest.json"
    path.write_bytes(
        _canonical(
            {"compatibility_epoch_id": "compatibility-sha256:" + "a" * 64}
        )
    )
    path.chmod(0o444)
    return path


def _preregistration(
    tmp_path: Path,
    *,
    plan_schema: str = PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
) -> tuple[Path, Path, Path, str]:
    contract = Path("deploy/ansible/lammps_task_authority_contract_v01.json")
    contract_payload = contract.read_bytes()
    contract_copy = tmp_path / "task-authority-contract.json"
    _write(contract_copy, contract_payload)
    contract_sha256 = _sha(contract_payload)
    created = datetime(2026, 11, 2, tzinfo=timezone.utc)
    plan = ProductionNativeRunPlan(
        schema_version=plan_schema,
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
        workload_image_sha256=(
            "b" * 64
            if plan_schema in {
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
                PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
            }
            else None
        ),
        workload_command_argv_sha256=(
            WORKLOAD_ARGV_SHA256
            if plan_schema == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04
            else None
        ),
        workload_command_argv_sha256s=(
            tuple(sorted((WORKLOAD_ARGV_SHA256, RESTART_ARGV_SHA256)))
            if plan_schema == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06
            else None
        ),
        apptainer_executable_sha256=(
            "d" * 64 if plan_schema == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04 else None
        ),
        apptainer_executable_sha256s=(
            ("d" * 64, "e" * 64)
            if plan_schema == PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06
            else None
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
    plan_schema: str = PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
) -> dict[str, object]:
    plan, binding, contract, contract_sha256 = _preregistration(
        tmp_path, plan_schema=plan_schema
    )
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
        "native-evidence-imported-rank-bound-not-measured"
    )
    assert created["schema_version"] == "ambit.lammps-native-evidence-import/v0.3"
    assert created["task_identity_count"] == 4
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
    assert created["nodes"][0]["local_task_ids"] == [0, 1]


def test_v04_import_preserves_frozen_workload_invocation(tmp_path: Path) -> None:
    root, manifests = _source(tmp_path, rank_network=True, snapshots=True)
    compatibility = _compatibility(tmp_path)
    destination = tmp_path / "v04-import"

    created = _create(
        tmp_path=tmp_path,
        destination=destination,
        root=root,
        manifests=manifests,
        compatibility=compatibility,
        plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    )
    replayed = verify_lammps_native_evidence_import(destination)

    assert created == replayed
    assert created["schema_version"] == "ambit.lammps-native-evidence-import/v0.4"
    assert created["status"] == (
        "native-evidence-imported-invocation-preregistered-not-measured"
    )
    assert created["workload_invocation"] == {
        "workload_image_sha256": "b" * 64,
        "workload_command_argv_sha256": WORKLOAD_ARGV_SHA256,
        "apptainer_executable_sha256": "d" * 64,
    }
    assert created["snapshot_channels"] == [
        "credential-context", "device-accelerator"
    ]
    assert created["nodes"][0]["snapshot_manifest_sha256s"].keys() == {
        "credential-context", "device-accelerator"
    }


def test_v05_import_proves_live_per_rank_invocation_coverage(
    tmp_path: Path,
) -> None:
    root, manifests = _source(
        tmp_path,
        rank_network=True,
        snapshots=True,
        invocations=True,
    )
    destination = tmp_path / "v05-import"

    created = _create(
        tmp_path=tmp_path,
        destination=destination,
        root=root,
        manifests=manifests,
        compatibility=_compatibility(tmp_path),
        plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    )

    assert verify_lammps_native_evidence_import(destination) == created
    assert created["schema_version"] == "ambit.lammps-native-evidence-import/v0.5"
    assert created["status"] == (
        "native-evidence-imported-live-applicability-not-measured"
    )
    assert created["invocation_observation_count"] == 4
    assert [
        item["global_task_id"]
        for node in created["nodes"]
        for item in node["invocation_observations"]
    ] == [0, 1, 2, 3]


def test_v06_import_accepts_each_exact_invocation_from_approved_sets(
    tmp_path: Path,
) -> None:
    root, manifests = _source(
        tmp_path,
        rank_network=True,
        snapshots=True,
        invocations=True,
    )
    destination = tmp_path / "v06-import"

    created = _create(
        tmp_path=tmp_path,
        destination=destination,
        root=root,
        manifests=manifests,
        compatibility=_compatibility(tmp_path),
        plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V06,
    )

    assert verify_lammps_native_evidence_import(destination) == created
    assert created["schema_version"] == "ambit.lammps-native-evidence-import/v0.6"
    assert created["workload_invocation"] == {
        "workload_image_sha256": "b" * 64,
        "workload_command_argv_sha256s": list(
            sorted((WORKLOAD_ARGV_SHA256, RESTART_ARGV_SHA256))
        ),
        "apptainer_executable_sha256s": ["d" * 64, "e" * 64],
    }


def test_import_rejects_incomplete_preregistered_task_identity_set(
    tmp_path: Path,
) -> None:
    root, manifests = _source(tmp_path)
    compatibility = _compatibility(tmp_path)
    package = root / "job_14428/step_0/node-packages/white-lion-node2"
    manifest_path = package / "transfer-manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    removed = "subjects/white-lion-node2.1.json"
    manifest["files"] = [item for item in manifest["files"] if item["path"] != removed]
    (package / removed).unlink()
    manifest_path.chmod(0o600)
    manifest_path.write_bytes(_canonical(manifest))
    manifest_path.chmod(0o400)
    receipt_path = package / "transfer-receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    receipt["manifest_sha256"] = _sha(manifest_path.read_bytes())
    receipt["file_count"] -= 1
    receipt["total_bytes"] = sum(item["size_bytes"] for item in manifest["files"])
    receipt_path.chmod(0o600)
    receipt_path.write_bytes(_canonical(receipt))
    receipt_path.chmod(0o400)
    changed_manifests = (manifests[0], (NODES[1], _sha(manifest_path.read_bytes())))

    with pytest.raises(
        LammpsNativeEvidenceImportError,
        match="task identity evidence is incomplete",
    ):
        _create(
            tmp_path=tmp_path,
            destination=tmp_path / "incomplete",
            root=root,
            manifests=changed_manifests,
            compatibility=compatibility,
        )


def test_import_preserves_rank_scoped_network_streams(tmp_path: Path) -> None:
    root, manifests = _source(tmp_path, rank_network=True)
    destination = tmp_path / "rank-network-import"
    created = _create(
        tmp_path=tmp_path,
        destination=destination,
        root=root,
        manifests=manifests,
        compatibility=_compatibility(tmp_path),
    )

    assert created["verification"] == "pass"
    for node in NODES:
        for local_task_id in (0, 1):
            assert (
                destination
                / "nodes"
                / node
                / "streams/network-service"
                / f"rank-{local_task_id}"
                / "events.raw"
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
