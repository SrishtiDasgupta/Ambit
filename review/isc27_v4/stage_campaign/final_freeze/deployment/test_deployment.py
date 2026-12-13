import copy
import json
from pathlib import Path
import pytest
from gates import assignment, approve, project_result

schedule = json.loads((Path(__file__).resolve().parents[1]/"schedule.json").read_bytes())


def test_all_scheduled_slots_and_predecessors():
    previous = "h-v4-gr4j-11"
    for slot, entry in schedule["slots"].items():
        assert assignment(schedule, slot) == (entry, previous)
        previous = slot
    with pytest.raises(ValueError):
        assignment(schedule, "h-v4-noaa-01")


def test_projection_and_evidence_limits():
    projection = {"pairs": [{"latest_producer": 1, "read_open": 2}], "clock_bounds": {}}
    expected = copy.deepcopy(projection)
    assert project_result({"q2_synchronised_clock_v4": projection}, {}) == {
        "questions": {}, "q2_synchronised_clock_v4": expected}
    with pytest.raises(KeyError):
        project_result({}, {})


def test_stop_blocks_successor():
    slot = next(iter(schedule["slots"]))
    entry, _ = assignment(schedule, slot)
    packet = dict(trial=slot, workflow=entry["workflow"], cohort=entry["cohort"], controller_rc=0,
                  stop_events=[], closure={k:{"complete":True} for k in ("archives","transcript","shell_receipts","provider","slurm","proxy")})
    approve(schedule, slot, packet)
    for change in (dict(stop_events=["gap"]),dict(closure={}),dict(cohort="variant"),dict(controller_rc=1)):
        with pytest.raises(ValueError):
            approve(schedule, slot, dict(packet, **change))


def test_production_receiver_checks_scanner_digest_before_start(tmp_path, monkeypatch):
    import hashlib
    import receiver_window as receiver

    tag = "f23r112345"
    monkeypatch.setattr(receiver, "run", lambda *args: pytest.fail("Receiver started before digest validation"))
    monkeypatch.setattr(receiver, "ROOT", tmp_path)
    monkeypatch.setattr(receiver, "OWNER", tmp_path / "owner")
    monkeypatch.setattr(receiver, "SOCKET", tmp_path / "socket")
    (tmp_path / "journals").mkdir()
    with pytest.raises(ValueError, match="digest"):
        receiver.window("begin", tag)
    raw = b"sealed bytes"
    (tmp_path / "journals" / (tag + ".prefix.json")).write_bytes(raw)
    with pytest.raises(ValueError, match="digest"):
        receiver.window("begin", tag, "0" * 64)
    assert not receiver.OWNER.exists()
    assert receiver.prefix_digest(tag, hashlib.sha256(raw).hexdigest()) == hashlib.sha256(raw).hexdigest()


def test_unlimited_partition_setup_and_accounting(tmp_path, monkeypatch):
    from src.ambit.isc_campaign_trial_lifecycle import verify_limit
    from unlimited_accounting import matches
    monkeypatch.setattr("subprocess.check_output", lambda *a, **k: "PartitionName=ambit MaxTime=UNLIMITED DefaultTime=NONE")
    verify_limit("UNLIMITED", tmp_path/"verified.json")
    job = dict(partition="ambit", submission_time_limit=["60", "60", "4294967295.0"], time_limit_raw="60")
    assert matches(job)
    assert matches(dict(job, submission_time_limit=["nil", "4294967295", "4294967295"], time_limit_raw="UNLIMITED"))
    assert not matches(dict(job, time_limit_raw="30"))
    assert not matches(dict(job, submission_time_limit=["60", "60", "4"]))
