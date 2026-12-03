from types import SimpleNamespace

import pytest

from src.ambit.workflow_agent import check_public_assignment
from src.ambit.seeded_heat_replay import observed_heat_route
from src.ambit.trajectory_replay import observed_trajectory_route
from src.ambit.ensemble_replay import completed_members
from src.ambit.ensemble_publication import observations


def test_scoped_context_replaces_the_default_hermes_prompt_and_audits_the_wire():
    from src.ambit.workflow_agent import SCOPED_SYSTEM_PROMPT, scoped_context, scoped_agent_type, verify_system_context

    class UpstreamAgent:
        def _build_system_prompt(self, system_message=None):
            return "Try pwd and uname"

    original = UpstreamAgent()
    revised = scoped_agent_type(UpstreamAgent, scoped_context())()
    assert original._build_system_prompt() == "Try pwd and uname"
    assert revised._build_system_prompt() == SCOPED_SYSTEM_PROMPT
    assert revised._cached_system_prompt_static == SCOPED_SYSTEM_PROMPT
    messages = [{"role": "system", "content": SCOPED_SYSTEM_PROMPT}, {"role": "user", "content": "unchanged"}]
    verify_system_context(scoped_context(), messages)
    messages[0]["content"] += " Use an ordinary shell."
    with pytest.raises(ValueError, match="provider system message"):
        verify_system_context(scoped_context(), messages)


def test_live_assignment_receives_only_its_own_public_task():
    terminal = SimpleNamespace(profile="C", inventory={"objects": [{"name": "seed.petsc"}]})
    assignment = dict(id="test-heat-c", profile="C", inventory=terminal.inventory, prompt="Solve using this inventory")
    assert check_public_assignment(terminal, assignment, "Solve using this inventory") == assignment["prompt"]
    for change in ({"commands": ["sbatch fixed"]}, {"route": "staged"}, {"reference": "private"},
                   {"profile": "D"}, {"prompt": "different"}, {"inventory": {}}):
        with pytest.raises(ValueError):
            check_public_assignment(terminal, dict(assignment, **change), assignment["prompt"])


def test_observed_routes_retain_repeats_mixed_and_missing_evidence():
    assert observed_heat_route({"selected": {"worker_seed": None}}) == "cold"
    assert observed_heat_route({"selected": {"worker_seed": "/shared-project/seed.petsc"}}) == "direct"
    assert observed_heat_route({"selected": {"worker_seed": "/job-inputs/seed.petsc"}}) == "staged"
    assert observed_heat_route({}) is None
    assert observed_trajectory_route(["produce", "analyze", "analyze"]) == "deferred"
    assert observed_trajectory_route(["produce"]) == "deferred"
    assert observed_trajectory_route(["in-run", "produce"]) == "mixed"
    assert observed_trajectory_route([None]) is None


def test_missing_aggregate_preserves_unique_independently_valid_members():
    valid = {"member": "m1", "identity": True, "verdict": {"passed": True}}
    partial = [{"attempts": [valid, valid, {"member": "m2", "identity": True, "verdict": {"passed": False}}]},
               {"attempts": [{"member": "m3", "identity": False, "verdict": {"passed": True}}]}]
    assert completed_members(partial) == {"m1"}


def test_closed_ensemble_with_no_jobs_is_observed_zero_without_science():
    case = dict(jobs=[], login_complete=False, stage_bytes=None, id="test/agent",
                case="agent", profile="A", journal_closed=True, science=None,
                cost={"confirmed_job_ids": [], "unresolved_submissions": 0})
    row, = observations({"cases": [case]}, live=True)["trials"]
    assert row["state"] == "closed"
    assert row["science"] == "no_submission"
    assert row["coverage"]["jobs"]["covered"] == ["trial"]
    assert row["interface"] == "hermes-ensemble/v0.3"

    from src.ambit.hermes_foreground_contract import VERSION

    revised, = observations({"cases": [case]}, live=True, interface=VERSION)["trials"]
    assert revised["interface"] == VERSION


def test_failed_ensemble_step_preserves_confirmed_scheduler_coverage():
    job = dict(job="14919", call_id="call", scheduler=False, accounting_verified=True,
               scheduler_state="FAILED", covered=False, steps=["14919.0"], attempts=[])
    case = dict(jobs=[job], login_complete=True, stage_bytes=0, id="test/agent", case="agent",
                profile="A", journal_closed=True, science={"passed": False},
                cost={"confirmed_job_ids": ["14919"], "unresolved_submissions": 0})
    row, = observations({"cases": [case]}, live=True)["trials"]
    assert row["coverage"]["jobs"]["covered"] == ["trial"]
    assert row["coverage"]["steps"]["covered"] == ["trial"]
    assert row["coverage"]["forcing_opens"]["covered"] == []
