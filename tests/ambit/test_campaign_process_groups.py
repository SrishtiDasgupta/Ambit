from types import SimpleNamespace as Record

from src.ambit.isc_campaign_process_groups import ProcessGroups
from src.ambit.schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent


def event(at, tid, tgid, payload):
    return Record(common=Record(boot_ns=at, sequence=at, pid=tid, tgid=tgid), event=payload)


def fork(at, tid, tgid, child):
    return event(at, tid, tgid, ForkEvent(tid, child, b'parent', b'child'))


def prefix():
    return [fork(1, 1, 1, 10), fork(2, 10, 10, 11), fork(3, 11, 10, 12),
            event(4, 10, 10, ExitEvent(10, b'leader', 0))]


def test_exec_by_group_member_preserves_process_birth_and_descendants():
    rows = prefix() + [event(6, 10, 10, ExecEvent(10, 11, b'/program', False)),
                       fork(7, 10, 10, 13), event(8, 10, 10, ExitEvent(10, b'program', 0))]
    groups = ProcessGroups(rows)
    assert groups.ancestry(11, 3)[0][:2] == (10, 1)
    assert groups.ancestry(10, 5)[0][:2] == (10, 1)
    assert groups.ancestry(10, 6)[0][:2] == (10, 1)
    assert [r[:2] for r in groups.ancestry(13, 9)] == [(13, 7), (10, 1)]
    assert not groups.ancestry(10, 9)
    assert not groups.ancestry(11, 7)


def test_reused_leader_id_cannot_be_joined_to_old_thread():
    rows = prefix() + [fork(5, 1, 1, 10), event(6, 10, 10, ExecEvent(10, 11, b'/x', False))]
    groups = ProcessGroups(rows)
    assert not groups.ancestry(10, 6)


def test_reused_tid_gets_new_birth_after_normal_exit():
    groups = ProcessGroups([fork(1, 1, 1, 10), event(2, 10, 10, ExitEvent(10, b'x', 0)),
                            fork(3, 2, 2, 10)])
    assert groups.ancestry(10, 4) == ((10, 3, 4),)


def test_round1_lammps_call_places_all_twelve_successful_exec_records():
    import json
    from pathlib import Path
    fixture = Path(__file__).resolve().parents[2] / (
        'review/isc27_v4/stage_campaign/round4/process_model/round1-call.json')
    data = json.loads(fixture.read_bytes())
    rows = []
    for seq, at, tid, tgid, kind, fields in data['process']:
        if kind == 'fork':
            payload = ForkEvent(**fields, parent_comm=b'task', child_comm=b'task')
        elif kind == 'exit':
            payload = ExitEvent(**fields, comm=b'task', priority=0)
        else:
            payload = ExecEvent(**fields, filename=b'/image', filename_truncated=False)
        row = event(at, tid, tgid, payload)
        row.common.sequence = seq
        rows.append(row)
    model = ProcessGroups(rows)
    root = (data['executor'], rows[0].common.boot_ns)
    credited = [r['sequence'] for r in data['success'] if r['at'] < data['return_ns']
                and root in [link[:2] for link in model.ancestry(r['pid'], r['at'])]]
    assert credited == list(range(48, 60))
    assert 395 in model.handovers


def test_exec_cannot_transfer_between_distinct_witnessed_thread_groups():
    rows = [fork(1, 1, 1, 10), fork(2, 10, 10, 11), fork(3, 11, 11, 12),
            event(4, 10, 10, ExitEvent(10, b'leader', 0)),
            event(5, 10, 10, ExecEvent(10, 11, b'/program', False))]
    assert not ProcessGroups(rows).ancestry(10, 5)


def test_group_ends_on_final_member_exit_without_exec():
    rows = prefix() + [event(6, 11, 10, ExitEvent(11, b'member', 0))]
    groups = ProcessGroups(rows)
    assert groups.ancestry(10, 5)[0][:2] == (10, 1)
    assert not groups.ancestry(10, 7)


def test_incomplete_stream_cannot_join_across_exec():
    rows = prefix() + [event(6, 10, 10, ExecEvent(10, 11, b'/program', False))]
    assert not ProcessGroups(rows, clean=False).ancestry(10, 6)
