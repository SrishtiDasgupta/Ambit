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
        "e3_scaling":60, "e3_open_rate":16, "e3_submission_storm":9, "t6":32, "e4":8, "hermes":24,
    }
    assert {(row["nodes"],row["ranks_per_node"]) for row in output["e3_scaling"]} == {
        (1,8),(2,8),(4,8),(8,8),(8,1),
    }
    assert all(row["total_ranks"] == row["nodes"]*row["ranks_per_node"] for row in output["e3_scaling"])
    assert {row["offered_per_node_per_second"] for row in output["e3_open_rate"]} == {64000}
    assert Counter(row["concurrency"] for row in output["e3_submission_storm"]) == {10:3,50:3,100:3}
    assert all(row["login"] == row["inside_admitted_jobs"] == row["concurrency"]//2
               for row in output["e3_submission_storm"])
    assert Counter(row["kind"] for row in output["e4"]) == {"smoke":2,"evidence":6}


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


def test_agent_contract_has_thirty_natural_trials_with_no_policy_contrast():
    draft = json.loads((STAGE / "agent_campaign_v4.json").read_bytes())
    slots = draft["slots"]
    assert draft["launch_authorized"] is False
    assert len(slots) == len({row["id"] for row in slots}) == 30
    assert Counter(row["route"] for row in slots) == {"noaa":10,"lammps":10,"gr4j":10}
    assert set(Counter((row["route"],row["task_variant"]) for row in slots).values()) == {5}
    assert draft["policy_contrast"] is None
    assert draft["call_to_process"]["interface_change"] is False
    assert all(row["status"] == "draft-unstarted" for row in slots)


def test_hermes_manifest_names_real_submissions_and_detached_execs():
    manifest = json.loads((STAGE / "scenario_trace_manifest.json").read_bytes())
    sessions = manifest["ordered_sessions"]
    assert [row["case"] for row in sessions] == ["s1-01","s2-01","s3-01","s4-01"]
    assert manifest["successful_controller_execs"] == 93
    assert manifest["observed_login_submissions"] == 5
    assert sessions[-1]["category_counts"]["fork_exec"] == 6
    assert manifest["s3_worker_submission"]["native_host"] != "white-lion-login"
    assert manifest["s3_worker_submission"]["child_job"] == "15619"
