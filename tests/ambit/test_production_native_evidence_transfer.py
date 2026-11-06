from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_native_evidence_transfer import (
    ProductionNativeEvidenceTransferError,
    ProductionNativeEvidenceTransferStore,
    build_production_native_node_evidence_bundle,
    transfer_production_native_node_evidence_bundle,
)
from src.ambit.production_native_apptainer_observation import (
    observe_production_native_apptainer_invocation,
    write_production_native_apptainer_invocation,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.schemas.production_distributed_slurm_launch import (
    ProductionSlurmTaskForkObservation,
)
from src.ambit.schemas.production_runtime_subject import (
    ProductionRuntimeSubject,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    decode_production_distributed_capture_record,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
    encode_production_distributed_capture_record,
)
from src.ambit.storage.json_production_distributed_slurm_launch import (
    encode_production_distributed_slurm_launch_record,
)
from src.ambit.storage.json_production_runtime_subject import (
    encode_production_runtime_subject,
)


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _source(tmp_path: Path) -> tuple[Path, Path]:
    step = tmp_path / "coordination/job_15001/step_0"
    step.mkdir(parents=True)
    plan = ProductionDistributedCapturePlan(
        run_id="run-native-001",
        nonce="a" * 64,
        cluster_name="white-lion",
        job_id=15001,
        expected_nodes=("white-lion-node1", "white-lion-node2"),
        release_sha256="b" * 64,
        compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(
                channel=channel,
                scope=ProductionChannelCaptureScope.ALLOCATION,
            )
            for channel in SensorChannel
        ),
        created_at_utc=datetime(2026, 10, 30, 11, tzinfo=timezone.utc),
    )
    write_production_distributed_capture_plan(step / "plan.json", plan)
    ready = ProductionNodeCaptureReady(
        run_id=plan.run_id,
        nonce=plan.nonce,
        cluster_name=plan.cluster_name,
        job_id=plan.job_id,
        node_name="white-lion-node1",
        boot_id="11111111-2222-4333-8444-555555555555",
        job_cgroup_path="/sys/fs/cgroup/slurm/job_15001",
        job_cgroup_id=123,
        activation_implementation_sha256="e" * 64,
        channel_precondition_sha256=tuple(
            (channel, str(index + 1) * 64)
            for index, channel in enumerate(SensorChannel)
        ),
        ready_at_utc=datetime(2026, 10, 30, 11, 1, tzinfo=timezone.utc),
    )
    write_production_distributed_capture_record(
        step / "capture-ready.white-lion-node1.json", ready
    )
    for local_task_id in (0, 1):
        lifetime = derive_process_lifetime_identity(
            boot_id=ready.boot_id,
            tgid=2000 + local_task_id,
            process_start_ticks=3000 + local_task_id,
        )
        subject = ProductionRuntimeSubject(
            run_id=plan.run_id,
            cluster_name=plan.cluster_name,
            job_id=plan.job_id,
            step_id="15001.0",
            node_name=ready.node_name,
            boot_id=ready.boot_id,
            pid=2000 + local_task_id,
            tgid=2000 + local_task_id,
            process_start_ticks=3000 + local_task_id,
            cgroup_path="/sys/fs/cgroup/slurm/job_15001/step_0",
            cgroup_id=4000,
            executable_sha256="f" * 64,
            process_lifetime_identity=lifetime,
        )
        fork = ProductionSlurmTaskForkObservation(
            run_id=plan.run_id,
            job_id=plan.job_id,
            step_id="15001.0",
            node_name=ready.node_name,
            local_task_id=local_task_id,
            task_pid=subject.pid,
            boot_id=subject.boot_id,
            process_start_ticks=subject.process_start_ticks,
            step_cgroup_path=subject.cgroup_path,
            step_cgroup_id=subject.cgroup_id,
            process_lifetime_identity_sha256=hashlib.sha256(
                lifetime.encode("ascii")
            ).hexdigest(),
            observed_at_utc=datetime(2026, 10, 30, 11, 2, tzinfo=timezone.utc),
        )
        (step / "subjects").mkdir(exist_ok=True)
        (step / "forks").mkdir(exist_ok=True)
        (step / "subjects" / f"{ready.node_name}.{local_task_id}.json").write_bytes(
            encode_production_runtime_subject(subject)
        )
        (step / "forks" / f"{ready.node_name}.{local_task_id}.json").write_bytes(
            encode_production_distributed_slurm_launch_record(fork)
        )
    stream = tmp_path / "runtime/process"
    stream.mkdir(parents=True)
    event = b'{"event":"exec"}\n'
    (stream / "process.jsonl").write_bytes(event)
    stream_manifest = _canonical({
        "files": [{
            "name": "process.jsonl",
            "sha256": hashlib.sha256(event).hexdigest(),
            "size_bytes": len(event),
        }],
        "run_id": "run-native-001",
        "schema_version": "ambit.process-channel-native-capture-manifest/v0.1",
    })
    (stream / "manifest.json").write_bytes(stream_manifest)
    seal = tmp_path / "seal"
    seal.mkdir()
    evidence_manifest = _canonical({
        "channel_preconditions": [],
        "event_streams": [{
            "channel": "process-lifecycle",
            "collector_exit_codes": [0],
            "manifest_sha256": hashlib.sha256(stream_manifest).hexdigest(),
            "output_directory": str(stream),
        }],
        "failure_codes": [],
        "job_id": 15001,
        "node_name": "white-lion-node1",
        "run_id": "run-native-001",
        "schema_version": "ambit.production-distributed-node-evidence/v0.1",
    })
    outcome = _canonical({"qualified": True})
    (seal / "node-evidence-manifest.json").write_bytes(evidence_manifest)
    (seal / "node-sensor-outcome.json").write_bytes(outcome)
    terminal = ProductionNodeCaptureTerminal(
        run_id="run-native-001",
        job_id=15001,
        node_name="white-lion-node1",
        boot_id="11111111-2222-4333-8444-555555555555",
        evidence_manifest_sha256=hashlib.sha256(evidence_manifest).hexdigest(),
        sensor_bundle_outcome_sha256=hashlib.sha256(outcome).hexdigest(),
        qualified=True,
        failure_codes=(),
        finished_at_utc=datetime(2026, 10, 30, 12, tzinfo=timezone.utc),
    )
    terminal_path = step / "capture-terminal.white-lion-node1.json"
    terminal_path.write_bytes(encode_production_distributed_capture_record(terminal))
    return terminal_path, seal


def test_chunked_transfer_retains_every_manifest_covered_byte(tmp_path: Path) -> None:
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(
        root=root, trusted_uid=root.stat().st_uid
    )

    transfer_production_native_node_evidence_bundle(
        bundle=bundle,
        send=store.accept,
        chunk_bytes=7,
    )

    destination = root / "job_15001/step_0/node-packages/white-lion-node1"
    assert (destination / "terminal.json").read_bytes() == terminal_path.read_bytes()
    assert json.loads(bundle.manifest)["schema_version"] == (
        "ambit.production-native-node-evidence-transfer/v0.2"
    )
    assert (destination / "subjects/white-lion-node1.0.json").is_file()
    assert (destination / "forks/white-lion-node1.1.json").is_file()
    assert (destination / "streams/process-lifecycle/process.jsonl").read_bytes() == b'{"event":"exec"}\n'
    receipt = json.loads((destination / "transfer-receipt.json").read_bytes())
    assert receipt["file_count"] == len(bundle.sources)
    assert receipt["total_bytes"] > 0
    assert receipt["transfer_duration_ns"] >= 0
    assert store.verify(bundle.manifest) == destination


def test_bundle_retains_v03_live_snapshot_packages(tmp_path: Path) -> None:
    terminal_path, seal = _source(tmp_path)
    evidence_path = seal / "node-evidence-manifest.json"
    evidence = json.loads(evidence_path.read_bytes())
    observations = []
    for channel in ("credential-context", "device-accelerator"):
        package = tmp_path / f"snapshot-{channel}"
        package.mkdir()
        payload = f"{channel}\n".encode()
        (package / "observation.json").write_bytes(payload)
        sums = (
            f"{hashlib.sha256(payload).hexdigest()}  observation.json\n"
        ).encode()
        (package / "SHA256SUMS").write_bytes(sums)
        observations.append({
            "channel": channel,
            "package_directory": str(package),
            "manifest_sha256": hashlib.sha256(sums).hexdigest(),
        })
    evidence["schema_version"] = "ambit.production-distributed-node-evidence/v0.3"
    evidence["snapshot_observations"] = observations
    stream = evidence["event_streams"][0]
    evidence["event_streams"] = [
        stream,
        {**stream, "channel": "filesystem"},
        {**stream, "channel": "network-service", "local_task_id": 0},
        {**stream, "channel": "network-service", "local_task_id": 1},
    ]
    evidence_payload = _canonical(evidence)
    evidence_path.write_bytes(evidence_payload)
    terminal = decode_production_distributed_capture_record(
        terminal_path.read_bytes()
    )
    terminal_path.write_bytes(encode_production_distributed_capture_record(
        replace(
            terminal,
            evidence_manifest_sha256=hashlib.sha256(evidence_payload).hexdigest(),
        )
    ))

    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )

    names = {name for name, _path in bundle.sources}
    assert "snapshots/credential-context/observation.json" in names
    assert "snapshots/device-accelerator/SHA256SUMS" in names


def test_bundle_retains_v05_snapshots_invocations_and_executable_authority(
    tmp_path: Path,
) -> None:
    terminal_path, seal = _source(tmp_path)
    evidence_path = seal / "node-evidence-manifest.json"
    evidence = json.loads(evidence_path.read_bytes())
    snapshots = []
    for channel in ("credential-context", "device-accelerator"):
        package = tmp_path / f"snapshot-{channel}"
        package.mkdir()
        payload = f"{channel}\n".encode()
        (package / "observation.json").write_bytes(payload)
        sums = f"{hashlib.sha256(payload).hexdigest()}  observation.json\n".encode()
        (package / "SHA256SUMS").write_bytes(sums)
        snapshots.append({
            "channel": channel,
            "package_directory": str(package),
            "manifest_sha256": hashlib.sha256(sums).hexdigest(),
        })
    stream = evidence["event_streams"][0]
    evidence["event_streams"] = [
        stream,
        {**stream, "channel": "filesystem"},
        {**stream, "channel": "network-service", "local_task_id": 0},
        {**stream, "channel": "network-service", "local_task_id": 1},
    ]
    evidence["snapshot_observations"] = snapshots
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    apptainer.write_bytes(b"apptainer\n")
    image.write_bytes(b"image\n")
    workload = ("/opt/lmp", "-in", "/input")
    workload_sha = hashlib.sha256(
        (json.dumps(list(workload), separators=(",", ":")) + "\n").encode()
    ).hexdigest()
    invocation_root = tmp_path / "invocations"
    invocation_root.mkdir(mode=0o700)
    invocation_bindings = []
    for local_task_id in (0, 1):
        observation = observe_production_native_apptainer_invocation(
            run_id="run-native-001",
            cluster_name="white-lion",
            job_id=15001,
            step_number=0,
            node_name="white-lion-node1",
            global_task_id=local_task_id,
            local_task_id=local_task_id,
            task_pid=2000 + local_task_id,
            job_argv=(
                str(apptainer), "exec", "--bind", "/input:/input:ro",
                "--pwd", "/work", str(image), *workload,
            ),
            expected_apptainer_sha256=hashlib.sha256(
                apptainer.read_bytes()
            ).hexdigest(),
            expected_image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
            expected_workload_argv_sha256=workload_sha,
        )
        path = invocation_root / f"white-lion-node1.{local_task_id}.json"
        write_production_native_apptainer_invocation(path, observation)
        invocation_bindings.append({
            "apptainer_sha256": observation.apptainer_sha256,
            "global_task_id": observation.global_task_id,
            "image_sha256": observation.image_sha256,
            "local_task_id": observation.local_task_id,
            "path": str(path),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "task_pid": observation.task_pid,
            "workload_argv_sha256": observation.workload_argv_sha256,
        })
    authority = tmp_path / "executable-authority"
    authority.mkdir(mode=0o700)
    authority_files = []
    for name in (
        "handoff.jsonl",
        "handoff.stderr",
        "runtime-provenance.json",
        "successful-exec.jsonl",
        "successful-exec.stderr",
    ):
        payload = b"" if name.endswith(".stderr") else (name + "\n").encode()
        (authority / name).write_bytes(payload)
        authority_files.append(
            {
                "name": name,
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size_bytes": len(payload),
            }
        )
    authority_manifest = _canonical(
        {
            "files": authority_files,
            "run_id": "run-native-001",
            "schema_version": (
                "ambit.trusted-executable-authority-capture/v0.1"
            ),
        }
    )
    (authority / "manifest.json").write_bytes(authority_manifest)
    evidence["schema_version"] = "ambit.production-distributed-node-evidence/v0.5"
    evidence["invocation_observations"] = invocation_bindings
    evidence["executable_authority_observation"] = {
        "collector_exit_codes": [0, 0],
        "handoff_observations": 2,
        "manifest_sha256": hashlib.sha256(authority_manifest).hexdigest(),
        "output_directory": str(authority),
        "successful_exec_observations": 2,
    }
    evidence_payload = _canonical(evidence)
    evidence_path.write_bytes(evidence_payload)
    terminal = decode_production_distributed_capture_record(
        terminal_path.read_bytes()
    )
    terminal_path.write_bytes(encode_production_distributed_capture_record(
        replace(
            terminal,
            evidence_manifest_sha256=hashlib.sha256(evidence_payload).hexdigest(),
        )
    ))

    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )

    names = {name for name, _path in bundle.sources}
    assert "snapshots/credential-context/observation.json" in names
    assert "invocations/white-lion-node1.0.json" in names
    assert "invocations/white-lion-node1.1.json" in names
    assert "executable-authority/handoff.jsonl" in names
    assert "executable-authority/successful-exec.jsonl" in names

    incomplete_manifest = _canonical(
        {
            "files": authority_files[:-1],
            "run_id": "run-native-001",
            "schema_version": (
                "ambit.trusted-executable-authority-capture/v0.1"
            ),
        }
    )
    (authority / "manifest.json").write_bytes(incomplete_manifest)
    evidence["executable_authority_observation"]["manifest_sha256"] = (
        hashlib.sha256(incomplete_manifest).hexdigest()
    )
    evidence_payload = _canonical(evidence)
    evidence_path.write_bytes(evidence_payload)
    terminal_path.write_bytes(
        encode_production_distributed_capture_record(
            replace(
                terminal,
                evidence_manifest_sha256=hashlib.sha256(
                    evidence_payload
                ).hexdigest(),
            )
        )
    )
    with pytest.raises(
        ProductionNativeEvidenceTransferError,
        match="executable authority manifest is invalid",
    ):
        build_production_native_node_evidence_bundle(
            terminal_path=terminal_path,
            seal_root=seal,
            step_number=0,
            trusted_uid=terminal_path.stat().st_uid,
        )


def test_bundle_rejects_incomplete_task_identity_pairs(tmp_path: Path) -> None:
    terminal_path, seal = _source(tmp_path)
    (terminal_path.parent / "forks/white-lion-node1.1.json").unlink()

    with pytest.raises(
        ProductionNativeEvidenceTransferError,
        match="task identity evidence is incomplete",
    ):
        build_production_native_node_evidence_bundle(
            terminal_path=terminal_path,
            seal_root=seal,
            step_number=0,
            trusted_uid=terminal_path.stat().st_uid,
        )


def test_transfer_rejects_changed_bytes_and_path_traversal(tmp_path: Path) -> None:
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(
        root=root, trusted_uid=root.stat().st_uid
    )
    bad = json.loads(bundle.manifest)
    bad["files"][0]["path"] = "../escape"
    with pytest.raises(ProductionNativeEvidenceTransferError):
        store.accept(_canonical({"action": "begin", "manifest": bad}))

    (seal / "node-sensor-outcome.json").write_bytes(b"changed\n")
    with pytest.raises(ProductionNativeEvidenceTransferError):
        transfer_production_native_node_evidence_bundle(
            bundle=bundle, send=store.accept, chunk_bytes=7
        )


def test_transfer_routes_concurrent_chunks_by_complete_identity(tmp_path: Path) -> None:
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(
        root=root, trusted_uid=root.stat().st_uid
    )
    manifest = json.loads(bundle.manifest)
    store.accept(_canonical({"action": "begin", "manifest": manifest}))
    digest = hashlib.sha256(bundle.manifest).hexdigest()
    source_name, source_path = bundle.sources[0]
    payload = source_path.read_bytes()
    request = {
        "action": "chunk",
        "data_base64": __import__("base64").b64encode(payload[:7]).decode("ascii"),
        "job_id": 15001,
        "manifest_sha256": digest,
        "node_name": "white-lion-node1",
        "offset": 0,
        "path": source_name,
        "run_id": "run-native-001",
        "step_number": 0,
    }
    store.accept(_canonical(request), expected_node="white-lion-node1")
    request["job_id"] = 15002
    with pytest.raises(ProductionNativeEvidenceTransferError, match="not active"):
        store.accept(_canonical(request), expected_node="white-lion-node1")


def test_interrupted_transfer_resumes_without_rewriting_committed_evidence(
    tmp_path: Path,
) -> None:
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(
        root=root, trusted_uid=root.stat().st_uid
    )
    calls = 0

    def interrupted(payload: bytes) -> bytes:
        nonlocal calls
        calls += 1
        response = store.accept(payload, expected_node="white-lion-node1")
        if calls == 3:
            raise ConnectionError("interrupted")
        return response

    with pytest.raises(ConnectionError):
        transfer_production_native_node_evidence_bundle(
            bundle=bundle, send=interrupted, chunk_bytes=7
        )
    transfer_production_native_node_evidence_bundle(
        bundle=bundle,
        send=lambda payload: store.accept(
            payload, expected_node="white-lion-node1"
        ),
        chunk_bytes=7,
    )
    destination = store.verify(bundle.manifest)
    before = (destination / "terminal.json").stat()
    transfer_production_native_node_evidence_bundle(
        bundle=bundle,
        send=lambda payload: store.accept(
            payload, expected_node="white-lion-node1"
        ),
        chunk_bytes=7,
    )
    after = (destination / "terminal.json").stat()
    assert (before.st_dev, before.st_ino, before.st_mtime_ns) == (
        after.st_dev,
        after.st_ino,
        after.st_mtime_ns,
    )


def test_terminal_is_not_admissible_until_its_exact_package_is_committed(
    tmp_path: Path,
) -> None:
    terminal_path, seal = _source(tmp_path)
    bundle = build_production_native_node_evidence_bundle(
        terminal_path=terminal_path,
        seal_root=seal,
        step_number=0,
        trusted_uid=terminal_path.stat().st_uid,
    )
    terminal = json.loads(terminal_path.read_bytes())
    root = tmp_path / "coordinator"
    root.mkdir(mode=0o700)
    store = ProductionNativeEvidenceTransferStore(
        root=root, trusted_uid=root.stat().st_uid
    )
    with pytest.raises(ProductionNativeEvidenceTransferError, match="not committed"):
        store.verify_terminal(terminal=terminal, step_number=0)
    transfer_production_native_node_evidence_bundle(
        bundle=bundle,
        send=lambda payload: store.accept(
            payload, expected_node="white-lion-node1"
        ),
        chunk_bytes=7,
    )
    assert store.verify_terminal(terminal=terminal, step_number=0).name == (
        "white-lion-node1"
    )
