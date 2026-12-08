from collections import Counter
import importlib.util
import json
from pathlib import Path

import pytest

STAGE = Path(__file__).resolve().parents[2] / "review/isc27_v4/stage_h"


def load_source(name):
    spec = importlib.util.spec_from_file_location(name, STAGE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_design_matrix_counts_and_each_worker_participates():
    output = load_source("schedules").schedules()
    assert output == json.loads((STAGE / "assignments.json").read_bytes())
    assert {name:len(rows) for name,rows in output.items() if isinstance(rows,list)} == {
        "e3_scaling":192, "e3_storm":480, "t6":64, "e4":48,
    }
    assert len({(row["nodes"],row["ranks_per_node"]) for row in output["e3_scaling"]}) == 12
    assert all(row["total_ranks"] == row["nodes"]*row["ranks_per_node"] for row in output["e3_scaling"])


def test_second_harness_retains_correlation_and_refuses_duplicate_proposals():
    second = load_source("second_harness")
    fixture = json.loads((STAGE / "second_harness_fixture.json").read_bytes())
    result = second.replay_one(fixture)
    assert result == json.loads((STAGE / "second_harness_offline.json").read_bytes())
    assert result["unoffered_tool_rejected"] == "search_files"
    assert result["live_provider_requests"] == 0
    proposal = dict(id="call",type="function",function=dict(name="terminal",arguments='{"command":"ls /project"}'))
    response = dict(model=fixture["model"],choices=[dict(finish_reason="tool_calls",
                    message=dict(tool_calls=[proposal,proposal]))])
    with pytest.raises(ValueError,match="one completed tool proposal"):
        second.proposal(response,fixture["model"])


def test_agent_contract_has_exactly_thirty_unstarted_paired_slots():
    draft = json.loads((STAGE / "agent_campaign_v4.json").read_bytes())
    slots = draft["slots"]
    assert draft["launch_authorized"] is False
    assert len(slots) == len({row["id"] for row in slots}) == 30
    assert set(Counter((row["route"],row["profile"]) for row in slots).values()) == {5}
    assert all(row["status"] == "draft-unstarted" for row in slots)


def test_hermes_analysis_retains_failed_assigned_arms():
    summarize = load_source("hermes_report").summarize
    rows = []
    for block in (1,2):
        for index,mode in enumerate(("off","default","default","off"),1):
            duration = 100 if mode == "off" else 140
            rows.append(dict(arm=f"b{block:02d}-{index}",mode=mode,
                        trace=dict(total_ns=duration,calls=[dict(dispatch_to_return_ns=duration//2)]*12)))
    rows[-1]["error"] = "mock refusal mismatch"
    report = summarize(rows)
    assert report["blocks"][0]["pair_ns"] == [40,40]
    assert report["incomplete"] == ["b02"]
    assert len(report["retained_arms"]) == 8
