import copy
import json
from pathlib import Path
import pytest
from gates import assignment, approve, project_result

schedule = json.loads((Path(__file__).resolve().parents[1]/"schedule.json").read_bytes())


def test_all_scheduled_slots_and_predecessors():
    previous = ""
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
