from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_process_scope_loader import (
    PilotProcessScopeLoaderError,
    load_verified_pilot_process_evidence,
    load_and_normalize_pilot_process_scope,
)
from src.ambit.pilot_process_scope_cli import main
from src.ambit.pilot_process_scope_normalizer import ProcessScopeRole
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_pilot_process_scope_normalization import (
    read_pilot_process_scope_normalization,
)
from tests.ambit.test_pilot_process_scope_normalizer import (
    JOB_BATCH_ID, JOB_ROOT, JOB_ROOT_ID, RUN_ID, SHA_A, SHA_B, SHA_C,
    UNKNOWN_DESCENDANT_ID, WORKLOAD_STEP_ID, clean_stream, event,
)
from src.ambit.storage.jsonl_process_sensor_records import write_process_sensor_stream


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(directory: Path, name: str, schema: str, files: list[str]) -> Path:
    entries = [
        {"name": item, "sha256": digest(directory / item), "size_bytes": (directory / item).stat().st_size}
        for item in files
    ]
    data = {
        "schema_version": schema, "run_id": RUN_ID, "nonce": "f" * 64,
        "deployment_plan_sha256": "d" * 64, "local_node_name": "white-lion-node1",
        "disposition": "job-verified" if name.startswith("job-") else "step-verified",
        "files": entries,
    }
    path = directory / name
    path.write_bytes(canonical(data))
    return path


def _stat(pid: int, parent_pid: int, start_ticks: int) -> bytes:
    fields = ["S", str(parent_pid), *(["0"] * 17), str(start_ticks)]
    return f"{pid} (process name) {' '.join(fields)}\n".encode()


def _add_parent_evidence(
    directory: Path,
    record: dict[str, object],
    *,
    child_pid: int,
    child_start: int,
    parent_pid: int,
    parent_start: int,
    parent_cgroup: str,
    parent_cgroup_id: int,
) -> list[str]:
    executable = b"/usr/sbin/slurmstepd"
    record["parent_process"] = {
        "child_pid": child_pid,
        "child_start_ticks": child_start,
        "parent_pid": parent_pid,
        "parent_parent_pid": 1,
        "parent_start_ticks": parent_start,
        "parent_user_ids": [0, 0, 0, 0],
        "parent_cgroup_path": parent_cgroup,
        "parent_cgroup_id": parent_cgroup_id,
        "parent_executable_target_hex": executable.hex(),
    }
    files = {
        "process-stat-before.txt": _stat(child_pid, parent_pid, child_start),
        "parent-status.txt": b"Name:\tslurmstepd\nUid:\t0\t0\t0\t0\n",
        "parent-stat-before.txt": _stat(parent_pid, 1, parent_start),
        "parent-cgroup.txt": f"0::{parent_cgroup}\n".encode(),
        "parent-executable-target.bin": executable,
        "parent-stat-after.txt": _stat(parent_pid, 1, parent_start),
    }
    for name, payload in files.items():
        (directory / name).write_bytes(payload)
    return list(files)


def sealed_tree(tmp_path: Path, records=None, *, with_parents: bool = False) -> Path:
    root = tmp_path / RUN_ID
    job = root / "job-verification"; step = root / "step-verification"
    terminal = root / "collector-terminal"
    for directory in (job, step, terminal): directory.mkdir(parents=True)
    job_record = {
        "schema_version": "ambit.pilot-harness-job-verification/v0.2" if with_parents else "ambit.pilot-harness-job-verification/v0.1", "run_id": RUN_ID,
        "nonce": "f" * 64, "local_node_name": "white-lion-node1",
        "local_boot_id": "22222222-2222-4222-8222-222222222222", "command_argv": ["scontrol"],
        "scheduler": {"cluster_name": "white-lion", "job_id": 14135, "user_id": 39200065,
                      "node_names": ["white-lion-node1"], "native_states": ["RUNNING"]},
        "process": {"pid": 10, "user_ids": [39200065] * 4, "process_start_ticks": 20,
                    "cgroup_path": f"{JOB_ROOT}/step_batch/user/task_0", "cgroup_id": JOB_BATCH_ID},
        "result": {"disposition": "job-verified", "failures": [], "job_id": 14135,
                   "allocated_node": "white-lion-node1", "verified_job_uid": 39200065},
    }
    job_files: list[str] = []
    if with_parents:
        job_files = _add_parent_evidence(
            job, job_record, child_pid=10, child_start=20,
            parent_pid=90, parent_start=9_000,
            parent_cgroup=f"{JOB_ROOT}/step_batch/slurm",
            parent_cgroup_id=90_090,
        )
    (job / "job-verification.json").write_bytes(canonical(job_record))
    job_manifest = manifest(job, "job-verification-manifest.json",
                            "ambit.pilot-harness-job-verification-manifest/v0.2" if with_parents else "ambit.pilot-harness-job-verification-manifest/v0.1",
                            [*job_files, "job-verification.json"])
    step_record = {
        "schema_version": "ambit.pilot-harness-step-verification/v0.2" if with_parents else "ambit.pilot-harness-step-verification/v0.1", "run_id": RUN_ID,
        "nonce": "f" * 64, "local_node_name": "white-lion-node1",
        "local_boot_id": "22222222-2222-4222-8222-222222222222", "command_argv": ["scontrol"],
        "scheduler": {"cluster_name": "white-lion", "job_id": 14135, "step_id": "14135.0",
                      "node_names": ["white-lion-node1"], "native_states": ["RUNNING"]},
        "process": {"pid": 11, "user_ids": [39200065] * 4, "process_start_ticks": 21,
                    "cgroup_path": f"{JOB_ROOT}/step_0/user/task_0", "cgroup_id": WORKLOAD_STEP_ID},
        "result": {"disposition": "step-verified", "failures": [], "job_id": 14135,
                   "step_id": "14135.0", "verified_job_uid": 39200065},
    }
    step_files: list[str] = []
    if with_parents:
        step_files = _add_parent_evidence(
            step, step_record, child_pid=11, child_start=21,
            parent_pid=91, parent_start=9_100,
            parent_cgroup=f"{JOB_ROOT}/step_0/slurm",
            parent_cgroup_id=91_091,
        )
    (step / "step-verification.json").write_bytes(canonical(step_record))
    step_manifest = manifest(step, "step-verification-manifest.json",
                             "ambit.pilot-harness-step-verification-manifest/v0.2" if with_parents else "ambit.pilot-harness-step-verification-manifest/v0.1",
                             [*step_files, "step-verification.json"])
    stream = terminal / "process.jsonl"
    if records is None:
        records = clean_stream(
            event(1, WORKLOAD_STEP_ID), event(2, UNKNOWN_DESCENDANT_ID)
        )
    write_process_sensor_stream(stream, records)
    terminal_result = {"collector_returncode": 0, "disposition": "sealed",
                       "event_count": len(records) - 3,
                       "failures": [], "process_stream_sha256": digest(stream),
                       "process_stream_size_bytes": stream.stat().st_size,
                       "terminal_health_sha256": "e" * 64}
    (terminal / "terminal-result.json").write_bytes(canonical(terminal_result))
    terminal_manifest_data = {"schema_version": "ambit.pilot-harness-collector-terminal-manifest/v0.1",
                              "run_id": RUN_ID, "plan_sha256": "d" * 64,
                              "files": [{"name": n, "sha256": digest(terminal / n),
                                         "size_bytes": (terminal / n).stat().st_size}
                                        for n in ("process.jsonl", "terminal-result.json")]}
    terminal_manifest = terminal / "manifest.json"
    terminal_manifest.write_bytes(canonical(terminal_manifest_data))
    outcome = {"schema_version": "ambit.pilot-harness-outcome/v0.1", "run_id": RUN_ID,
               "nonce": "f" * 64, "deployment_plan_sha256": "d" * 64,
               "collector_sealed_transition_sha256": "1" * 64, "job_id": 14135,
               "step_id": "14135.0", "node_name": "white-lion-node1",
               "job_verification_sha256": digest(job_manifest),
               "collector_context_sha256": "2" * 64,
               "step_verification_sha256": digest(step_manifest),
               "workload_completion_sha256": "3" * 64,
               "collector_terminal_sha256": digest(terminal_manifest),
               "completed_at_utc": "2026-10-06T19:43:39.649097Z"}
    (root / "run-outcome.json").write_bytes(canonical(outcome))
    return root


def test_loader_verifies_sealed_chain_derives_identity_and_writes_result(tmp_path) -> None:
    root = sealed_tree(tmp_path)
    output = tmp_path / "normalization.json"
    result = load_and_normalize_pilot_process_scope(root, output)
    assert result.event_count == 2
    assert [item.scope_role for item in result.events] == [
        ProcessScopeRole.VERIFIED_WORKLOAD_STEP,
        ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT,
    ]
    assert read_pilot_process_scope_normalization(output) == result


def test_loader_rejects_a_changed_manifest_member_before_normalizing(tmp_path) -> None:
    root = sealed_tree(tmp_path)
    path = root / "job-verification/job-verification.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(PilotProcessScopeLoaderError, match="manifest"):
        load_and_normalize_pilot_process_scope(root, tmp_path / "out.json")


def test_loader_never_replaces_an_existing_output(tmp_path) -> None:
    root = sealed_tree(tmp_path); output = tmp_path / "out.json"
    load_and_normalize_pilot_process_scope(root, output)
    with pytest.raises(FileExistsError):
        load_and_normalize_pilot_process_scope(root, output)


def test_loader_reconstructs_hash_bound_parent_anchors_and_links(tmp_path) -> None:
    records = clean_stream(
        event(1, 90_090),
        event(2, JOB_BATCH_ID),
        event(3, 91_091),
        event(4, WORKLOAD_STEP_ID),
    )
    root = sealed_tree(tmp_path, records, with_parents=True)

    verified = load_verified_pilot_process_evidence(root)

    assert {item.pid for item in verified.verified_anchors} == {10, 11, 90, 91}
    assert {
        (item.child_pid, item.parent_pid, item.relation_role)
        for item in verified.verified_parent_links
    } == {
        (10, 90, "verified-batch-parent"),
        (11, 91, "verified-workload-step-parent"),
    }


def test_cli_runs_the_same_strict_path_and_prints_only_a_short_summary(
    tmp_path, capsys
) -> None:
    root = sealed_tree(tmp_path); output = tmp_path / "out.json"

    assert main([str(root), str(output)]) == 0

    assert capsys.readouterr().out.splitlines() == [
        f"output={output}",
        "events=2",
        "verified-job-root=0",
        "verified-batch-scope=0",
        "verified-workload-step=1",
        "unresolved-job-descendant=1",
    ]
