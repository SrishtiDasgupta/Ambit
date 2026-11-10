from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.native_step_derivation import derive_rank_evidence, derive_channels
from tests.ambit import test_lammps_native_rank_process_binding as ranks


def test_generic_rank_derivation_replays_exact_process_lifetimes_and_step_identity(tmp_path: Path) -> None:
    imported, canonical = ranks._fixture(tmp_path)
    native = {"run_id": ranks.RUN_ID, "job_id": ranks.JOB_ID, "step_number": 0,
              "task_id": "task:dataset-report", "node_count": 1, "task_identity_count": 2,
              "nodes": [{"node_name": ranks.NODE, "local_task_ids": [0, 1]}]}
    output = tmp_path / "rank-evidence"
    report = derive_rank_evidence(native, imported, canonical, output, create=True)
    assert report == derive_rank_evidence(native, imported, canonical, output, create=False)
    assert report["rank_count"] == 2
    assert report["task_id"] == "task:dataset-report"
    assert report["schema_version"] == "ambit.native-step-rank-evidence/v0.1"
    from src.ambit.production_native_authority_binding_inputs import decode_native_identity_evidence_set
    evidence = decode_native_identity_evidence_set((output / "native-identity-evidence.json").read_bytes())
    assert evidence[0].source_artifact_id.endswith(f":{ranks.JOB_ID}:0")
    projection = output / "nodes" / ranks.NODE / "task-process-projection.json"
    projection.chmod(0o600)
    projection.write_bytes(projection.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="rank projection"):
        derive_rank_evidence(native, imported, canonical, output, create=False)


def test_canonicalization_requires_every_registered_rank_and_exact_native_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import src.ambit.native_step_derivation as module
    from types import SimpleNamespace
    native = {"run_id": "dataset-run", "node_count": 1, "job_id": 42,
              "step_number": 1, "task_id": "task:dataset-report", "task_identity_count": 2,
              "nodes": [{"node_name": "node-a", "local_task_ids": [0, 1]}]}
    source = tmp_path / "import"
    for name in ("process-lifecycle", "filesystem", "network-service/rank-0", "network-service/rank-1"):
        root = source / "nodes/node-a/streams" / name
        root.mkdir(parents=True)
        (root / "manifest.json").write_bytes(b"native manifest\n")
        (root / "manifest.json").chmod(0o400)
    def materialize(source: Path, output: Path):
        output.mkdir(parents=True)
        (output / "native-capture-manifest.json").write_bytes((source / "manifest.json").read_bytes())
        (output / "native-capture-manifest.json").chmod(0o400)
        return verify(output)
    def verify(output: Path):
        return SimpleNamespace(run_id="dataset-run", lost_record_count=0, event_count=1,
                               disposition=SimpleNamespace(value="collected"), manifest_sha256="a" * 64)
    monkeypatch.setattr(module, "_channel_functions", lambda channel: (materialize, verify))
    output = tmp_path / "canonical"
    report = derive_channels(native, source, output, create=True)
    assert len(report["channels"]) == 4
    assert report == derive_channels(native, source, output, create=False)
    manifest = output / "nodes/node-a/network-service/rank-1/native-capture-manifest.json"
    manifest.chmod(0o600)
    manifest.write_bytes(b"different retained raw source\n")
    with pytest.raises(ValueError, match="native capture manifest"):
        derive_channels(native, source, output, create=False)


def test_context_rejects_task_and_step_substitution(tmp_path: Path) -> None:
    from src.ambit.native_step_derivation_context import NativeStepDerivationContext
    native = {"run_id": "dataset-run", "job_id": 42, "step_number": 1,
              "node_count": 1, "task_id": "task:dataset-report", "task_identity_count": 2}
    canonical = {**native, "status": "native-streams-canonicalized-binding-pending"}
    bound = {**canonical, "rank_count": 2}
    context = NativeStepDerivationContext(tmp_path, tmp_path, tmp_path, native, canonical, bound)
    assert context.task_id == "task:dataset-report"
    with pytest.raises(ValueError, match="identity"):
        replace(context, ranks={**bound, "step_number": 0})
    with pytest.raises(ValueError, match="identity"):
        replace(context, canonical={**canonical, "task_id": "task:different"})


def test_worker_execution_uses_generic_contract_and_never_duplicates_scheduler(tmp_path: Path) -> None:
    import hashlib
    import json
    from datetime import datetime, timezone
    from src.ambit.native_step_derivation_context import NativeStepDerivationContext
    from src.ambit.native_step_derivation import derive_execution
    from src.ambit.production_native_apptainer_observation import (
        ProductionNativeApptainerInvocation, encode_production_native_apptainer_invocation,
    )
    from src.ambit.storage.json_pilot_task_process_projection import encode_pilot_task_process_projection
    from src.ambit.storage.jsonl_process_sensor_records import encode_process_sensor_record
    from src.ambit.storage.json_trusted_executable_handoff import encode_trusted_executable_handoff_stream
    from src.ambit.storage.json_trusted_successful_exec import encode_trusted_successful_exec_stream
    from tests.ambit.test_production_operation_normalizer import process_stream, projection
    from tests.ambit.test_trusted_successful_exec import _sources
    node = "white-lion-node3"
    native_root, canonical_root, rank_root = (tmp_path / name for name in ("native", "canonical", "ranks"))
    def write(path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        path.chmod(0o400)
    write(native_root / "SHA256SUMS", b"retained-source-fixture\n")
    write(canonical_root / "nodes" / node / "process-lifecycle/process.jsonl",
          b"".join(encode_process_sensor_record(value) for value in process_stream()))
    projected = projection()
    write(rank_root / "nodes" / node / "task-process-projection.json", encode_pilot_task_process_projection(projected))
    handoff, success = _sources()
    write(native_root / "nodes" / node / "executable-authority/handoff.jsonl",
          encode_trusted_executable_handoff_stream(handoff))
    write(native_root / "nodes" / node / "executable-authority/successful-exec.jsonl",
          encode_trusted_successful_exec_stream(success))
    argv = ("/bin/worker", "exec", "--bind", "/data:/data:ro", "--pwd", "/data",
            "/images/data.sif", "/opt/data-report")
    workload = ("/opt/data-report",)
    digest = lambda values: hashlib.sha256((json.dumps(list(values), separators=(",", ":")) + "\n").encode()).hexdigest()
    invocation = ProductionNativeApptainerInvocation(
        run_id=projected.run_id, cluster_name="white-lion", job_id=14154, step_number=0,
        node_name=node, global_task_id=0, local_task_id=0, task_pid=200,
        job_argv=argv, job_argv_sha256=digest(argv), apptainer_path="/bin/worker", apptainer_sha256="a" * 64,
        image_path="/images/data.sif", image_sha256="b" * 64,
        workload_argv=workload, workload_argv_sha256=digest(workload), observed_at_utc=datetime.now(timezone.utc),
    )
    write(native_root / "nodes" / node / "invocations" / f"{node}.0.json",
          encode_production_native_apptainer_invocation(invocation))
    native = {"run_id": projected.run_id, "job_id": 14154, "step_number": 0,
              "node_count": 1, "task_id": "task:dataset-report", "task_identity_count": 1}
    canonical = dict(native)
    rank = {**native, "rank_count": 1, "nodes": [{"node_name": node,
             "rank_bindings": [{"local_task_id": 0}]}]}
    context = NativeStepDerivationContext(native_root, canonical_root, rank_root, native, canonical, rank)
    summary, observations = derive_execution(native_root, canonical_root, rank_root, None, None, _context=context)
    assert summary["schema_version"] == "ambit.native-step-execution-observations/v0.1"
    assert summary["resolved_paired_executable_count"] == 1
    assert summary["scheduler_observation_count"] == 0
    assert all(value.task_id in {None, "task:dataset-report"} for value in observations)
    assert all(not value.operation.startswith("scheduler.") for value in observations)
    with pytest.raises(ValueError, match="duplicate scheduler"):
        derive_execution(native_root, canonical_root, rank_root, tmp_path, tmp_path, _context=context)
