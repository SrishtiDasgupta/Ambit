import pytest

from src.ambit.isc_scope_admission import assess_binding, audit_job_bindings, contain_steps


def test_late_binding_reports_earliest_witnessed_unbound_event():
    verdict = assess_binding(capture_started_ns=90, cgroup_first_seen_ns=100,
                             binding_ready_ns=180, event_times_ns=[190, 130, 110, 180])
    assert verdict["flags"] == ["cgroup-appeared-after-capture-start", "binding-after-cgroup-seen"]
    assert verdict["first_unbound_event_boottime_ns"] == 110
    assert verdict["unbound_event_status"] == "witnessed"


def test_binding_gap_without_event_witness_is_explicit():
    result = assess_binding(capture_started_ns=110, cgroup_first_seen_ns=100,
                            binding_ready_ns=120, event_times_ns=[])
    assert result["flags"] == ["binding-after-cgroup-seen"]
    assert result["first_unbound_event_boottime_ns"] is None
    assert result["unbound_event_status"] == "no-event-witness-in-gap"


def test_missing_binding_retains_prebinding_witness():
    result = assess_binding(capture_started_ns=100, cgroup_first_seen_ns=100,
                            binding_ready_ns=None, event_times_ns=[101])
    assert result["flags"] == ["binding-missing"]
    assert result["first_unbound_event_boottime_ns"] == 101


def test_missing_cgroup_has_a_report_even_if_capture_never_starts_collectors():
    result = assess_binding(capture_started_ns=100, cgroup_first_seen_ns=None,
                            binding_ready_ns=None, event_times_ns=[])
    assert result["flags"] == ["cgroup-not-seen", "binding-missing"]


def test_event_can_fall_between_capture_start_and_first_cgroup_observation():
    result = assess_binding(capture_started_ns=90, cgroup_first_seen_ns=100,
                            binding_ready_ns=100, event_times_ns=[95])
    assert result["flags"] == ["cgroup-appeared-after-capture-start", "unbound-event-witnessed"]
    assert result["first_unbound_event_boottime_ns"] == 95


@pytest.mark.parametrize("binding", [89, 99, -10])
def test_impossible_binding_clock_order_fails_closed(binding):
    with pytest.raises(ValueError):
        assess_binding(capture_started_ns=90, cgroup_first_seen_ns=100,
                       binding_ready_ns=binding, event_times_ns=[])


def test_extern_is_a_v2_scheduler_input_and_outside_scientific_timing():
    rows = [
        "42|COMPLETED|0:0|n[1-2]|a|d|30",
        "42.batch|COMPLETED|0:0|n1|a|d|30",
        "42.extern|COMPLETED|0:0|n[1-2]|a|d|30",
        "42.0|COMPLETED|0:0|n[1-2]|b|c|2",
    ]
    result = contain_steps("42", rows)
    assert result["v2_inputs"][0]["step"] == "extern"
    assert result["v2_inputs"][0]["included_in_workload_timing"] is False
    assert result["scientific_step"]["step"] == "0"
    assert result["scientific_step"]["elapsed_seconds"] == 2
    with pytest.raises(ValueError):
        contain_steps("42", [*rows, rows[-1].replace(".0|", ".1|")])


def test_missing_host_and_unbound_event_are_never_admitted():
    gap = assess_binding(capture_started_ns=90, cgroup_first_seen_ns=95,
                         binding_ready_ns=150, event_times_ns=[100])
    expected = {"42": {"node4", "node5"}}
    checks = {"42": {"node4": gap}}
    result = audit_job_bindings(expected, checks)
    assert not result["accepted"]
    assert [(row["host"], row["reason"]) for row in result["failures"]] == [
        ("node4", "unbound-event-witnessed"), ("node5", "missing-binding-coverage")]
    assert result["flagged"][0]["first_unbound_event_boottime_ns"] == 100


def test_s3_continuation_submitter_must_be_the_parent_worker():
    from src.ambit.isc_scope_admission import matches_submission_role

    parent = {"host": "white-lion-login", "dependency": None}
    child = {"host": "white-lion-node1", "dependency": "afterok:15574"}
    assert matches_submission_role("parent", parent, first_worker="white-lion-node1")
    assert matches_submission_role("child", child, first_worker="white-lion-node1", parent_job="15574")
    assert not matches_submission_role("child", parent, first_worker="white-lion-node1", parent_job="15574")
    assert not matches_submission_role("child", child, first_worker="white-lion-node1", parent_job="15579")
    assert not matches_submission_role("child", child, first_worker="white-lion-node1")
    assert not matches_submission_role("parent", child, first_worker="white-lion-node1")
