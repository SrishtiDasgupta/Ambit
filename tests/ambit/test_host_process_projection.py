from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.host_process_projection import derive_host_process_projection
from src.ambit.pilot_task_ancestry_normalizer import VerifiedProcessAnchor
from src.ambit.pilot_task_process_projection import PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02
from src.ambit.schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent, ProcessEventKind, ProcessLifecycleEvent
from src.ambit.storage.json_pilot_task_ancestry import decode_pilot_task_ancestry, encode_pilot_task_ancestry
from src.ambit.storage.json_pilot_task_process_projection import decode_pilot_task_process_projection, encode_pilot_task_process_projection
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream, encode_process_sensor_record
from tests.ambit.test_jsonl_process_sensor_records import context, common, started, stopped


def source(*, loss=0, reused_root=False, child_scope=42) -> bytes:
    def execute(sequence, pid, tgid, old_pid=None, cgroup=42):
        return ProcessLifecycleEvent(replace(common(sequence, boot_ns=110 + sequence), pid=pid, tgid=tgid,
                                            cgroup_id=cgroup), ProcessEventKind.EXEC,
                                     ExecEvent(tgid, pid if old_pid is None else old_pid, b"/usr/bin/same-name", False))
    def fork(sequence, parent, tgid, child):
        return ProcessLifecycleEvent(replace(common(sequence, boot_ns=110 + sequence), pid=parent, tgid=tgid,
                                            cgroup_id=42), ProcessEventKind.FORK,
                                     ForkEvent(parent, child, b"parent", b"child"))
    events = [execute(1, 100, 100), fork(2, 100, 100, 200), execute(3, 200, 200, cgroup=child_scope),
              execute(4, 9000, 9000), fork(5, 200, 200, 201), execute(6, 200, 200, old_pid=201, cgroup=child_scope)]
    if reused_root:
        events.append(fork(7, 200, 200, 100))
    return b"".join(encode_process_sensor_record(item) for item in (
        replace(context(), node_name="login-a", target_cgroup_id=42, target_cgroup_path="/sys/fs/cgroup/owned-controller"),
        started(), *events,
        replace(stopped(), boot_ns=200, kernel_events_observed=len(events) + loss, ring_events_submitted=len(events),
                ring_reservation_failures=loss, userspace_events_received=len(events), events_written=len(events)),
    ))


def derive(*, task="task:table-summary", payload=None):
    return derive_host_process_projection(run_id="generic-run", contract_task_id=task,
        process_payload=source() if payload is None else payload,
        anchor=VerifiedProcessAnchor(100, 4242, 42, "trusted-controller-enrollment"),
        enrolled_boottime_ns=105, controller_finished_boottime_ns=190)


@pytest.mark.parametrize("task", ["task:table-summary", "task:socket-diagnostic"])
def test_host_projection_binds_only_causally_rooted_tasks_with_no_slurm_identity(task: str) -> None:
    result = derive(task=task)
    assert result.projection.schema_version == "ambit.host-task-process-projection/v0.1"
    assert result.ancestry.schema_version == "ambit.host-task-ancestry/v0.1"
    tasks = {item.pid: item for item in result.projection.task_vertices}
    bindings = {item.task_vertex_id: item for item in result.attributions}
    for pid in (100, 200, 201):
        assert bindings[tasks[pid].task_vertex_id].contract_task_id == task
        assert bindings[tasks[pid].task_vertex_id].reason == "observed-controller-lineage"
    assert bindings[tasks[9000].task_vertex_id].contract_task_id is None
    assert bindings[tasks[9000].task_vertex_id].reason == "process-not-rooted-in-controller-lineage"
    assert bindings[tasks[100].task_vertex_id].active_until_boottime_ns == 190
    assert bindings[tasks[201].task_vertex_id].active_until_boottime_ns == 116
    assert decode_pilot_task_process_projection(encode_pilot_task_process_projection(result.projection)) == result.projection
    assert decode_pilot_task_ancestry(encode_pilot_task_ancestry(result.ancestry)) == result.ancestry
    assert b"job_id" not in encode_pilot_task_ancestry(result.ancestry)
    assert b"verified-workload-step" not in encode_pilot_task_process_projection(result.projection)


def test_host_roles_cannot_be_relabelled_as_a_legacy_pilot_schema() -> None:
    with pytest.raises(ValueError, match="scope|schema"):
        replace(derive().projection, schema_version=PILOT_TASK_PROCESS_PROJECTION_SCHEMA_V02)
    for encode, decode, value in (
        (encode_pilot_task_ancestry, decode_pilot_task_ancestry, derive().ancestry),
        (encode_pilot_task_process_projection, decode_pilot_task_process_projection, derive().projection),
    ):
        with pytest.raises(ValueError):
            decode(encode(value).replace(b"verified-target-cgroup", b"verified-workload-step"))


def test_descendant_scope_uncertainty_does_not_erase_observed_ancestry() -> None:
    result = derive(payload=source(child_scope=43))
    child = next(item for item in result.projection.process_vertices if item.tgid == 200)
    assert child.scope_classification_status.value in {"mixed", "unclassified"}
    assert any(item.process_vertex_id == child.process_vertex_id and item.contract_task_id is not None for item in result.attributions)


def test_fork_birth_identities_are_source_qualified_while_verified_anchor_is_stable() -> None:
    first = derive()
    records = list(decode_process_sensor_stream(source()))
    records[0] = replace(records[0], collector_pid=records[0].collector_pid + 1)
    second = derive(payload=b"".join(encode_process_sensor_record(item) for item in records))
    first_ids = {item.tgid: item.process_vertex_id for item in first.projection.process_vertices}
    second_ids = {item.tgid: item.process_vertex_id for item in second.projection.process_vertices}
    assert first_ids[100] == second_ids[100]
    assert first_ids[200] != second_ids[200]
    assert first_ids[9000] != second_ids[9000]


def test_attribution_ends_at_task_exit_or_nonleader_exec_handoff() -> None:
    records = list(decode_process_sensor_stream(source()))
    ending = ProcessLifecycleEvent(replace(common(7, boot_ns=120), pid=200, tgid=200, cgroup_id=42),
                                   ProcessEventKind.EXIT, ExitEvent(200, b"child", 120))
    records.insert(-1, ending)
    records[-1] = replace(records[-1], kernel_events_observed=7, ring_events_submitted=7,
                          userspace_events_received=7, events_written=7)
    result = derive(payload=b"".join(encode_process_sensor_record(item) for item in records))
    tasks = {item.task_vertex_id: item.pid for item in result.projection.task_vertices}
    endings = {tasks[item.task_vertex_id]: item.active_until_boottime_ns for item in result.attributions}
    assert endings[201] == 116
    assert endings[200] == 120
    assert endings[100] == 190


def test_reused_pid_without_a_new_birth_cannot_inherit_attribution() -> None:
    records = list(decode_process_sensor_stream(source()))
    ending = ProcessLifecycleEvent(replace(common(7, boot_ns=120), pid=200, tgid=200, cgroup_id=42),
                                   ProcessEventKind.EXIT, ExitEvent(200, b"child", 120))
    reuse = ProcessLifecycleEvent(replace(common(8, boot_ns=121), pid=200, tgid=200, cgroup_id=42),
                                  ProcessEventKind.EXEC, ExecEvent(200, 200, b"/usr/bin/same-name", False))
    records[-1:-1] = [ending, reuse]
    records[-1] = replace(records[-1], kernel_events_observed=8, ring_events_submitted=8,
                          userspace_events_received=8, events_written=8)
    with pytest.raises(ValueError, match="reuse|retired"):
        derive(payload=b"".join(encode_process_sensor_record(item) for item in records))


@pytest.mark.parametrize("payload", [source(loss=1), source(reused_root=True)])
def test_loss_and_reused_anchor_pid_fail_closed(payload: bytes) -> None:
    with pytest.raises(ValueError, match="clean|reuse|anchor"):
        derive(payload=payload)
