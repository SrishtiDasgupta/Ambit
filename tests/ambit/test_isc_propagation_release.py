"""Acceptance checks for the corrected offline propagation edition."""
from scripts.prepare_isc_propagation_release_v02 import coverage_state, reconcile_population


def test_coverage_keeps_zero_absence_and_partial_separate():
    assert coverage_state({"total": 0}, {}) == "exact-zero"
    assert coverage_state({"total": None, "subtotal": 0, "coverage": {"status": "not-applicable"}}, {}) == "inapplicable"
    assert coverage_state({"total": None, "subtotal": 3, "coverage": {"expected": ["a", "b"], "covered": ["a"]}}, {}) == "partial"
    assert coverage_state({"total": None, "subtotal": 0, "coverage": {"expected": ["a"], "covered": []}}, {}) == "unresolved"
    empty = {"submissions": {"closed_zero": True}}
    assert coverage_state({"total": None, "coverage": {"status": "not-applicable"}, "definition": {"actor": "worker"}}, empty) == "unexecuted"


def test_population_does_not_allow_a_substitute_for_a_frozen_assignment():
    import pytest

    frozen = {("trajectory", "trajectory-03", "C"): {"id": "T310", "plan_sha256": "frozen"}}
    same = {"T310": {"id": "T310", "workflow": "trajectory", "block": "trajectory-03", "profile": "C"}}
    assert reconcile_population(same, frozen) == {"T310"}
    with pytest.raises(ValueError, match="assignment"):
        reconcile_population({"T995": {**same["T310"], "id": "T995"}}, frozen)
