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


def handover_source(*, retired_thread=False, foreign_thread=False, repeated=False):
    records = list(decode_process_sensor_stream(source()))
    events = list(records[2:-1])
    # Match the real failure shape: a thread has demonstrated its TGID, the
    # leader exits, then sched_process_exec explicitly reports old_pid != pid.
    events.pop()  # Replace the original nonleader exec.
    def event(sequence, pid, tgid, kind, payload):
        return ProcessLifecycleEvent(replace(common(sequence, boot_ns=110 + sequence),
            pid=pid, tgid=tgid, cgroup_id=42), kind, payload)
    events.append(event(6, 201, 9000 if foreign_thread else 200, ProcessEventKind.FORK,
                        ForkEvent(201, 202, b'thread', b'child')))
    if retired_thread:
        events.append(event(7, 201, 200, ProcessEventKind.EXIT, ExitEvent(201, b'thread', 120)))
    sequence = len(events) + 1
    events.append(event(sequence, 200, 200, ProcessEventKind.EXIT, ExitEvent(200, b'leader', 120)))
    events.append(event(sequence + 1, 200, 200, ProcessEventKind.EXEC, ExecEvent(200, 201, b'/bin/runtime', False)))
    events.append(event(sequence + 2, 200, 200, ProcessEventKind.FORK, ForkEvent(200, 203, b'parent', b'child')))
    if repeated:
        sequence = len(events) + 1
        events.append(event(sequence, 200, 200, ProcessEventKind.FORK, ForkEvent(200, 204, b'parent', b'thread')))
        events.append(event(sequence + 1, 200, 200, ProcessEventKind.EXIT, ExitEvent(200, b'leader', 120)))
        events.append(event(sequence + 2, 200, 200, ProcessEventKind.EXEC, ExecEvent(200, 204, b'/bin/next', False)))
    sequence = len(events) + 1
    events.append(event(sequence, 200, 200, ProcessEventKind.EXIT, ExitEvent(200, b'final', 120)))
    terminal = replace(records[-1], kernel_events_observed=len(events), ring_events_submitted=len(events),
                       userspace_events_received=len(events), events_written=len(events))
    return b''.join(encode_process_sensor_record(item) for item in (*records[:2], *events, terminal))


@pytest.mark.parametrize('repeated', [False, True])
def test_nonleader_exec_can_take_retired_leader_pid_without_bridging_inactive_gap(repeated):
    result = derive(payload=handover_source(repeated=repeated))
    tasks = {item.pid: item for item in result.projection.task_vertices}
    intervals = [item for item in result.attributions if item.task_vertex_id == tasks[200].task_vertex_id]
    assert [(item.active_from_boottime_ns, item.active_until_boottime_ns) for item in intervals] == (
        [(112, 117), (118, 121), (122, 123)] if repeated else [(112, 117), (118, 120)])
    assert all(item.contract_task_id == 'task:table-summary' for item in intervals)
    caller = next(item for item in result.attributions if item.task_vertex_id == tasks[201].task_vertex_id)
    assert caller.active_until_boottime_ns == 118
    assert any(item.parent_task_vertex_id == tasks[200].task_vertex_id
               and item.child_task_vertex_id == tasks[203].task_vertex_id
               for item in result.projection.task_forks)


@pytest.mark.parametrize('changes', [{'retired_thread': True}, {'foreign_thread': True}])
def test_retired_or_foreign_thread_cannot_revive_a_leader_pid(changes):
    with pytest.raises(ValueError, match='retired|TGID|handover'):
        derive(payload=handover_source(**changes))


def test_only_explicit_nonleader_exec_can_use_the_interval_endpoint():
    from src.ambit.host_process_projection import exec_within_task_interval
    events = [x for x in decode_process_sensor_stream(handover_source()) if isinstance(x, ProcessLifecycleEvent)]
    handoff = next(x for x in events if x.event_kind is ProcessEventKind.EXEC and x.event.old_pid != x.event.pid)
    assert exec_within_task_interval(handoff, 115, 118)
    assert not exec_within_task_interval(handoff, 115, 117)
    ordinary = replace(handoff, event=replace(handoff.event, old_pid=handoff.event.pid))
    assert not exec_within_task_interval(ordinary, 115, 118)
    assert exec_within_task_interval(ordinary, 115, 119)


def test_observed_container_thread_topology_preserves_all_execs_and_handover_gap():
    import json
    from pathlib import Path
    # Derived topology from the 20261113 exec-image failure. IDs, clock values,
    # names and executable paths are synthetic; original raw evidence is intact.
    rows = json.loads((Path(__file__).parent / 'fixtures/nonleader_exec_handover_topology.json').read_text())
    events = []
    for sequence, row in enumerate(rows, 1):
        kind, pid, tgid, *fields = row
        payload = (ForkEvent(*fields, b'parent', b'child') if kind == 'fork' else
                   ExecEvent(*fields, b'/usr/bin/workload', False) if kind == 'exec' else ExitEvent(pid, b'task', 120))
        events.append(ProcessLifecycleEvent(replace(common(sequence, boot_ns=110 + sequence),
            pid=pid, tgid=tgid, cgroup_id=42), ProcessEventKind(kind), payload))
    records = list(decode_process_sensor_stream(source()))
    terminal = replace(records[-1], boot_ns=400, kernel_events_observed=len(events), ring_events_submitted=len(events),
                       userspace_events_received=len(events), events_written=len(events))
    result = derive_host_process_projection(run_id='topology-regression', contract_task_id='task:generic',
        process_payload=b''.join(encode_process_sensor_record(item) for item in (*records[:2], *events, terminal)),
        anchor=VerifiedProcessAnchor(100, 4242, 42, 'trusted-controller-enrollment'),
        enrolled_boottime_ns=105, controller_finished_boottime_ns=300)
    assert len(events) == 89
    assert len(result.projection.exec_observations) == 8
    task = next(item for item in result.projection.task_vertices if item.pid == 114)
    assert [(row.active_from_boottime_ns, row.active_until_boottime_ns)
            for row in result.attributions if row.task_vertex_id == task.task_vertex_id] == [(112, 128), (129, 193)]


@pytest.mark.parametrize("payload", [source(loss=1), source(reused_root=True)])
def test_loss_and_reused_anchor_pid_fail_closed(payload: bytes) -> None:
    with pytest.raises(ValueError, match="clean|reuse|anchor"):
        derive(payload=payload)
