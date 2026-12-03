"""Retrospective propagation rules, independent of workflow and site."""
from src.ambit.study_propagation import (
    branch_factors, compare, endpoints, footprint, retry_edges, work_union,
)
from src.ambit.study_propagation_binding import ordinary_binding
from src.ambit.study_propagation_binding import write_once_origin


def test_endpoints_preserve_unrelated_dispatch_and_batched_reply():
    frames = [
        {"turn": 2, "proposals": ["unrelated", "other"], "feedback": {"refused": {"member": "r"}}},
        {"turn": 3, "proposals": ["submission"], "feedback": {"refused": {"member": "s"}}},
    ]
    calls = {"unrelated": {"sequence": 2}, "submission": {"sequence": 3}}
    visit = endpoints("refused", 1, frames, calls, {"submission": ["8"]}, closed=True)
    assert visit["immediate_reply"]["proposals"] == ["unrelated", "other"]
    assert visit["next_dispatch"]["call"] == "unrelated"
    assert visit["next_accept"]["jobs"] == ["8"]
    assert visit["next_accept"]["intervening_dispatches"] == 1
    assert endpoints("absent", 1, [], {}, {}, closed=True)["next_accept"]["state"] == "unresolved"


def test_retries_match_visible_obligation_across_intervening_producer_and_dedup():
    def attempt(id_, sequence, units, state, feedback=()):
        return dict(id=id_, sequence=sequence, level="job", units=units, state=state,
                    feedback={key: {"member": "issuer-request"} for key in feedback})

    a = attempt("analysis-1", 1, ["histogram", "another"], "failed")
    producer = attempt("produce", 2, ["trajectory"], "success")
    b = attempt("analysis-2", 3, ["histogram"], "success", ["analysis-1"])
    result = retry_edges([a, producer, b, b])
    assert [(e["prior"], e["next"], e["unit"]) for e in result if e["state"] == "confirmed"] == [
        ("analysis-1", "analysis-2", "histogram")]
    assert retry_edges([a, producer, {**b, "feedback": {}}])[0]["state"] == "unresolved"
    assert retry_edges([a, {**a, "id": "another", "sequence": 2},
                        {**b, "feedback": a["feedback"]}])[0]["state"] == "unresolved"


def test_union_preserves_occurrences_and_shared_ownership():
    events = {"r0": {"value": 1}, "r1": {"value": 1}, "unowned": {"value": 1}}
    out = work_union(events, {"one": ["r0", "r1", "r0"], "two": ["r0"]})
    assert out == {"exclusive": ["r1"], "shared": ["r0"], "outside": ["unowned"], "union": ["r0", "r1"]}


def test_identity_and_directed_differences_with_incomplete_and_zero():
    assert compare({"total": 4}, {"total": 6}) == 2
    assert compare({"subtotal": 4}, {"subtotal": 6}) is None
    factors = branch_factors(5, 2, 3, 2, 7)
    assert factors["work_per_assignment"] == 1.4
    assert factors["identity_exact"]
    assert branch_factors(5, 0, 0, 0, 0)["visits_per_reached"] is None
    assert branch_factors(5, 2, 3, 0, 0)["work_per_response"] is None


def test_failed_open_can_have_rank_and_no_resolved_target():
    row = dict(id="one", stage="workload", actor="worker", unit="occurrence", outcome="failed",
               operation="open", job="1", step="0", rank=1, process=None, target=None, value=1)
    observed = footprint([row])
    assert observed["ranks"] == [("1", "0", 1)]
    assert observed["objects"] == []
    assert observed["stage_resource"][0]["event_count"] == 1


def test_ordinary_group_intent_does_not_establish_four_member_executions():
    intent = {"application": ["ensemble", "/job-inputs/forcing", "m1", "m2", "m3", "m4"]}
    declared = ["m1", "m2", "m3", "m4"]
    job = ordinary_binding("ensemble", intent, {"scientific_result": "fail", "completed": ["m3"]}, declared)
    assert set(job["selected"]) == set(declared)
    assert job["member_outcomes"] == {"m3": "success"}


def test_write_once_summary_attributes_first_completed_write_and_later_reuse():
    assert write_once_origin([(26, 1, "success"), (36, 1, "success")]) == (26, 1)
    assert write_once_origin([(26, 2, "refused"), (36, 1, "success")]) == (36, 1)
    assert write_once_origin([(1, 1, "failed"), (26, 1, "success")]) is None
    assert write_once_origin([(1, 1, "unknown"), (26, 1, "success")]) is None
    assert write_once_origin([(26, 1, "success"), (26, 1, "success")]) is None
