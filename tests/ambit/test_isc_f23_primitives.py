"""Portable checks of the userspace changes proposed for F2.3."""
import pytest

from src.ambit.observer_capture_storage import decode_storage_policy, recording_segment_bytes, recording_segment_seconds
from src.ambit.isc_campaign_v4_recipes import lammps_layout


def storage():
    return dict(spool="/var/lib/ambit/s", archive="/nfshome/a", workers=2, segment_bytes=16 * 1024**2,
                segment_seconds=30, minimum_free_bytes=0, delivery_grace_seconds=30, worker_stop_seconds=5)


def test_f22_policy_keeps_its_shape_and_cadence():
    before = storage()
    assert decode_storage_policy(before) == before
    assert recording_segment_seconds(before, "success") == 30


def test_f23_controller_only_success_override():
    policy = decode_storage_policy(dict(storage(), success_segment_seconds=1, success_segment_bytes=16384))
    assert recording_segment_seconds(policy, "success") == 1
    assert recording_segment_bytes(policy, "success") == 16384
    assert recording_segment_bytes(policy, "process") == 16 * 1024**2
    assert {recording_segment_seconds(policy, channel) for channel in (
        "process", "filesystem", "network-connect", "network-dns")} == {30}


@pytest.mark.parametrize("value", [True, 0, float("nan"), 3601, "1"])
def test_invalid_success_override_rejected(value):
    with pytest.raises(ValueError, match="timing"):
        decode_storage_policy(dict(storage(), success_segment_seconds=value))


def test_lammps_storage_mounts_use_separate_trees(tmp_path):
    root = tmp_path / "campaign"
    work = root / "jobs" / "123"
    work.mkdir(parents=True)
    inputs, scratch = lammps_layout(root, "123")
    for path in (inputs, scratch):
        assert path.is_dir()
        assert path != work and work not in path.parents and path not in work.parents
    assert inputs not in scratch.parents and scratch not in inputs.parents


def test_prolog_rejects_stale_boot_cgroup_and_unadmitted_marker():
    from dataclasses import asdict
    from src.ambit.isc_f23_prolog import Allocation, wait_for_recording

    allocation = Allocation("node", "current-boot", "123", 100)
    time = [1]
    stale = (dict(asdict(allocation), boot="old", cgroup_id=33, admitted=True, collectors_ready_ns=1),
             dict(asdict(allocation), cgroup_id=34, admitted=True, collectors_ready_ns=1),
             dict(asdict(allocation), cgroup_id=33, admitted=False, collectors_ready_ns=1),
             dict(asdict(allocation), cgroup_id=33, admitted=True, collectors_ready_ns=101))
    rows = iter(stale)
    result = wait_for_recording(allocation, 1, lambda: 33, lambda: next(rows, None),
                                clock=lambda: time[0], sleep=lambda _: time.__setitem__(0, time[0] + 50),
                                budget_ns=501)
    assert result["status"] == "ready" and result["finished_ns"] == 151


def test_prolog_times_out_without_treating_a_missing_cgroup_as_ready():
    from src.ambit.isc_f23_prolog import Allocation, wait_for_recording

    allocation = Allocation("node", "boot", "123", 100)
    now = [0]
    result = wait_for_recording(allocation, 0, lambda: None, lambda: None,
                                clock=lambda: now[0], sleep=lambda delay: now.__setitem__(0, now[0]+round(delay*1e9)),
                                budget_ns=100_000_000)
    assert result["status"] == "timeout" and result["gap"]
    assert result["finished_ns"] == 100_000_000
