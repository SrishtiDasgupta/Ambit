from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.network_socket_subtree_qualification import assess_events, assess_descriptor_io
from src.ambit.schemas.network_sensor_records import NetworkOperation as Op
from tests.ambit.test_network_sensor_records import connect_event as socket_event


def fixture():
    probes = tuple({"case": case, "pid": 100 + i, "cgroup_id": 42 + i,
        "uid": 1000, "gid": 1000, "network_namespace_inode": 900,
        "released": 10 + i * 100, "finished": 90 + i * 100, "returncode": 0}
        for i, case in enumerate(("root", "existing-child", "late-nested-child", "outside-sibling")))
    # Use real typed fixtures; each required operation is independently assessed.
    events = tuple(replace(socket_event(), operation=Op.SHUTDOWN,
        common=replace(socket_event().common, pid=p["pid"], tgid=p["pid"],
            cgroup_id=p["cgroup_id"], uid=1000, gid=1000, network_namespace_inode=900,
            boot_ns=p["released"] + 1)) for p in probes[:3])
    return probes, events


def test_scope_requires_each_included_probe_and_excludes_sibling():
    probes, events = fixture()
    assert assess_events(events, probes, {Op.SHUTDOWN}) == 3
    with pytest.raises(ValueError, match="coverage"):
        assess_events(events[:-1], probes, {Op.SHUTDOWN})
    p = probes[-1]
    outside = replace(events[0], common=replace(events[0].common, pid=p["pid"],
        tgid=p["pid"], cgroup_id=p["cgroup_id"], boot_ns=p["released"] + 1))
    with pytest.raises(ValueError, match="scope"):
        assess_events(events + (outside,), probes, {Op.SHUTDOWN})


def test_scope_rejects_actor_or_interval_substitution():
    probes, events = fixture()
    for changes in ({"uid": 0}, {"cgroup_id": 999}, {"boot_ns": 9999}, {"tgid": 999}):
        altered = replace(events[0], common=replace(events[0].common, **changes))
        with pytest.raises(ValueError, match="identity"):
            assess_events((altered,) + events[1:], probes, {Op.SHUTDOWN})


def test_no_worker_success_can_replace_required_socket_operations():
    probes, events = fixture()
    with pytest.raises(ValueError, match="coverage"):
        assess_events(events, probes, {Op.SHUTDOWN, Op.CONNECT})
    altered = ({**probes[0], "returncode": 1},) + probes[1:]
    with pytest.raises(ValueError, match="task result"):
        assess_events(events, altered, {Op.SHUTDOWN})


def descriptor_events():
    probes, base = fixture()
    events = tuple(replace(event, operation=op, bytes_transferred=size)
        for event in base for size in (7, 11, 13) for op in (Op.SEND, Op.RECEIVE))
    return probes, events


def test_descriptor_io_requires_exact_scalar_vector_and_socket_transfer_counts():
    probes, events = descriptor_events()
    assert assess_descriptor_io(events, probes) == 18


@pytest.mark.parametrize('change', ['omit-write', 'omit-writev', 'duplicate', 'pipe', 'short'])
def test_descriptor_io_cannot_pass_with_missing_duplicate_or_non_socket_records(change):
    probes, source = descriptor_events()
    events = list(source)
    if change == 'omit-write':
        events.pop(2)
    elif change == 'omit-writev':
        events.pop(4)
    elif change == 'duplicate':
        events.append(events[0])
    elif change == 'pipe':
        events.append(replace(events[0], bytes_transferred=17))
    else:
        events[0] = replace(events[0], bytes_transferred=6)
    with pytest.raises(ValueError, match='descriptor I/O coverage'):
        assess_descriptor_io(tuple(events), probes)


@pytest.mark.environment_dependent
def test_descriptor_workload_performs_real_io_without_native_capture_claim():
    from src.ambit.network_socket_subtree_qualification import _workload
    _workload()


def test_playbook_pins_all_sources_and_separately_replays_without_scope_overclaim():
    source = (Path(__file__).resolve().parents[2] / "deploy/ansible/network_socket_subtree_qualification_v01.yml").read_text()
    assert "hosts: login" in source and "become_user: root" in source
    assert "force: false" in source and "checksum_algorithm: sha256" in source
    assert "Independently replay retained native evidence" in source
    assert "loss_and_interruption_qualified" in source
    assert "not (tree_replay.stdout | from_json).full_workflow_qualified" in source
    assert "ambit.network-socket-subtree-qualification/v0.2" in source
    assert '.descriptor_io_coverage' in source
    assert '.non_socket_controls' in source
