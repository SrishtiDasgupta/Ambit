from __future__ import annotations

import pytest

from src.ambit.scheduler_evidence_coverage import (
    NativeSchedulerEvidence, assess_scheduler_evidence,
)
from src.ambit.controller_scheduler_coverage import replay_scheduler_coverage
from tests.ambit.test_controller_scheduler_coverage import fixture
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind


def native(kind="native-executable-capture", count=3, clean=True, unresolved=0):
    return NativeSchedulerEvidence(kind, "a" * 64, count, clean, unresolved)


def test_missing_source_and_present_empty_capture_are_distinct_and_neither_proves_absence():
    absent = assess_scheduler_evidence(native_sources=())
    empty = assess_scheduler_evidence(native_sources=(native(count=0),))
    assert absent["evidence_state"] == "unavailable"
    assert empty["evidence_state"] == "present"
    assert absent["sources"] == []
    assert empty["sources"][0]["observation_count"] == 0
    for result in (absent, empty):
        assert result["applicability"] == "unresolved"
        assert result["not_applicable_established"] is False
        assert result["operation_inventory_complete"] is False
        assert result["scheduler_coverage_admitted"] is False
        assert result["gateway_adapter"] is None


@pytest.mark.parametrize("kind", ["native-executable-capture", "native-network-capture"])
def test_native_evidence_requires_no_gateway_and_cannot_invent_scheduler_results(kind):
    result = assess_scheduler_evidence(native_sources=(native(kind),))
    assert result["gateway_required"] is False
    assert result["sources"][0]["source_kind"] == kind
    assert result["selected_operation_count"] == 0
    assert result["sources"][0]["scheduler_operation_semantics"] == "not-established"
    assert result["sources"][0]["scheduler_outcome_semantics"] == "not-established"
    assert {item["operation"] for item in result["operation_coverage"]} == {"submit", "query", "cancel"}
    for item in result["operation_coverage"]:
        assert item["complete_attempt_inventory"] is False
        assert item["selected_operation_count"] == 0
    assert "scheduler-access-outside-registered-gateway" not in result["admission_blockers"]
    assert "scheduler-operation-inventory-incomplete" in result["admission_blockers"]


@pytest.mark.parametrize("kind", list(ControllerSchedulerOperationKind))
def test_replayed_optional_gateway_adds_only_its_selected_operation(tmp_path, monkeypatch, kind):
    failed = kind is ControllerSchedulerOperationKind.QUERY
    source, arguments = fixture(tmp_path, monkeypatch, kind=kind, command_rc=int(failed))
    gateway = replay_scheduler_coverage(sources=(source,), **arguments)
    result = assess_scheduler_evidence(native_sources=(native(),), gateway=gateway)
    assert result["applicability"] == "observed-applicable"
    assert result["operations"] == gateway["operations"]
    selected = next(row for row in result["operation_coverage"] if row["operation"] == kind.value)
    assert selected["confirmed_operation_count"] == 1
    assert selected["outcome_counts"] == {"succeeded": int(not failed), "failed": int(failed), "unknown": 0}
    assert result["operation_inventory_complete"] is False
    assert result["scheduler_coverage_admitted"] is False
    # Inventory registration is optional. Its absence is not an error by itself.
    assert "gateway-adapter-incomplete" not in result["admission_blockers"]


def test_unresolved_source_binding_is_preserved(tmp_path, monkeypatch):
    source, arguments = fixture(tmp_path, monkeypatch, unrelated_gateway=True)
    gateway = replay_scheduler_coverage(sources=(source,), **arguments)
    result = assess_scheduler_evidence(gateway=gateway)
    assert result["unresolved_operation_count"] == 1
    assert result["applicability"] == "unresolved"
    assert result["operations"][0]["reason"] == "gateway-process-lineage-unresolved"
    assert "scheduler-operation-binding-unresolved" in result["admission_blockers"]


@pytest.mark.parametrize("change", ["loss", "identity"])
def test_native_loss_and_identity_uncertainty_cannot_be_erased(change):
    result = assess_scheduler_evidence(native_sources=(native(
        clean=change != "loss", unresolved=1 if change == "identity" else 0,
    ),))
    assert "scheduler-supporting-source-incomplete" in result["admission_blockers"]
    assert result["scheduler_coverage_admitted"] is False


@pytest.mark.parametrize("kwargs", [
    {"source_kind": "caller-authored-complete-inventory"},
    {"manifest_sha256": "invalid"}, {"observation_count": True},
    {"observation_count": -1}, {"channel_clean": 1},
    {"unresolved_identity_count": 4}, {"unresolved_identity_count": True},
])
def test_native_descriptor_rejects_unsupported_or_ambiguous_claims(kwargs):
    fields = dict(source_kind="native-executable-capture", manifest_sha256="a" * 64,
                  observation_count=3, channel_clean=True, unresolved_identity_count=0)
    with pytest.raises(ValueError):
        NativeSchedulerEvidence(**{**fields, **kwargs})


def test_duplicate_native_source_is_not_counted_twice():
    with pytest.raises(ValueError, match="duplicate"):
        assess_scheduler_evidence(native_sources=(native(), native()))


def test_replayed_gateway_cannot_claim_broader_scope_through_extra_flags(tmp_path, monkeypatch):
    source, arguments = fixture(tmp_path, monkeypatch)
    gateway = replay_scheduler_coverage(sources=(source,), **arguments)
    with pytest.raises(ValueError, match="scope"):
        assess_scheduler_evidence(gateway={**gateway, "operation_inventory_complete": True})
    # A non-capability field does not change the assessment's own admission result.
    result = assess_scheduler_evidence(gateway={**gateway, "scheduler_coverage_admitted": True})
    assert result["scheduler_coverage_admitted"] is False


def test_unknown_outcome_survives_assessment_without_becoming_blocked(tmp_path, monkeypatch):
    source, arguments = fixture(tmp_path, monkeypatch)
    gateway = replay_scheduler_coverage(sources=(source,), **arguments)
    # Exercise the pure decision boundary with an unknown adapter outcome.
    # This is not a claim that the retained fixture recorded an unknown result.
    gateway["operations"][0]["outcome"] = "unknown"
    result = assess_scheduler_evidence(gateway=gateway)
    assert result["operations"][0]["outcome"] == "unknown"
    assert result["operation_coverage"][0]["outcome_counts"] == {
        "succeeded": 0, "failed": 0, "unknown": 1,
    }
    assert "scheduler-operation-outcome-unknown" in result["admission_blockers"]


def test_native_source_replays_actual_sealed_pair_without_gateway(tmp_path, monkeypatch):
    from tests.ambit import test_controller_executable_capture as capture
    from src.ambit.controller_process_capture import activate_controller_process_capture
    captured, frozen, options, executable_options = capture.fixture(tmp_path, monkeypatch)
    process = activate_controller_process_capture(**options, system=capture.process.ControllerSystem())
    executable = capture.activate_controller_executable_capture(**executable_options, system=capture.System())
    capture.process.enroll_and_finish(captured, frozen, options)
    executable.require_enrollment()
    process.stop(controller_finished_boottime_ns=180)
    sealed = executable.stop(controller_finished_boottime_ns=180)
    receipt = capture.verify_controller_executable_capture(
        store=captured, directory=executable_options["output_directory"],
        expected_manifest_sha256=sealed["manifest_sha256"],
    )
    result = assess_scheduler_evidence(native_sources=(NativeSchedulerEvidence(
        "native-executable-capture", receipt["manifest_sha256"],
        receipt["successful_exec_observation_count"], receipt["executable_channel_clean"],
        receipt["unresolved_executable_count"],
    ),))
    assert result["sources"][0]["observation_count"] == 1
    assert result["sources"][0]["unresolved_identity_count"] == 0
    assert result["selected_operation_count"] == 0
    assert result["gateway_adapter"] is None
