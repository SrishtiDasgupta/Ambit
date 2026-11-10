from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import os

import pytest

from src.ambit.production_native_run_registry import (
    ProductionNativeRunBinding,
    ProductionNativeRunRegistry,
    ProductionNativeRunRegistryError,
    assess_production_native_step_selection,
)
from tests.ambit.test_production_native_run_registry import plan, registry


def binding(*, step: int = 0, attempt: int = 1, job: int = 700) -> ProductionNativeRunBinding:
    return ProductionNativeRunBinding(
        run_id="independent-workflow", attempt_ordinal=attempt,
        cluster_name="white-lion", job_id=job, step_number=step,
        execution_uid=39200065,
        allocated_nodes=("node-a", "node-b", "node-c", "node-d"),
        expected_task_count=4 if attempt == 1 else 8,
    )


def test_selected_step_zero_does_not_cover_registered_step_one() -> None:
    frozen = plan(run_id="independent-workflow")
    first, second = binding(), binding(step=1)
    report = assess_production_native_step_selection(
        plan=frozen, registered=(second, first), selected=(first,),
    )
    assert report["all_registered_steps_selected"] is False
    assert report["unselected_registered_steps"] == [{
        "attempt_ordinal": 1, "cluster_name": "white-lion", "job_id": 700, "step_number": 1,
    }]
    assert report["full_workflow_qualified"] is False
    assert report["scope"] == "registered-step-selection-only"


def test_complete_selection_still_does_not_claim_complete_workflow_or_reachability() -> None:
    frozen = plan(run_id="independent-workflow")
    values = (binding(), binding(step=1), binding(attempt=2, job=701))
    report = assess_production_native_step_selection(plan=frozen, registered=values, selected=values)
    assert report["all_registered_steps_selected"] is True
    assert report["unselected_registered_steps"] == []
    assert report["full_workflow_qualified"] is False
    assert report["scheduler_reconciliation"] == "pending"


def test_step_limit_is_a_ceiling_and_does_not_invent_an_unexecuted_step() -> None:
    report = assess_production_native_step_selection(
        plan=plan(run_id="independent-workflow"), registered=(binding(),), selected=(binding(),),
    )
    assert report["all_registered_steps_selected"] is True
    assert report["registered_step_count"] == 1


def test_empty_registry_is_pending_rather_than_vacuously_complete() -> None:
    report = assess_production_native_step_selection(
        plan=plan(run_id="independent-workflow"), registered=(), selected=(),
    )
    assert report["all_registered_steps_selected"] is False
    assert report["full_workflow_qualified"] is False


@pytest.mark.parametrize("change", ["run", "job", "shape", "step-gap", "duplicate", "allocation"])
def test_registry_inconsistency_fails_closed(change: str) -> None:
    first = binding()
    second = binding(step=1)
    if change == "run":
        second = replace(second, run_id="another-workflow")
    elif change == "job":
        second = replace(second, job_id=701)
    elif change == "shape":
        second = replace(second, expected_task_count=8)
    elif change == "step-gap":
        first, second = binding(step=1), binding(attempt=2, job=701)
    elif change == "duplicate":
        second = first
    else:
        second = replace(second, allocated_nodes=("node-e", "node-b", "node-c", "node-d"))
    with pytest.raises(ProductionNativeRunRegistryError):
        assess_production_native_step_selection(
            plan=plan(run_id="independent-workflow"), registered=(first, second), selected=(first,),
        )


def test_selected_binding_must_equal_registered_binding_in_every_field() -> None:
    with pytest.raises(ProductionNativeRunRegistryError, match="selected binding"):
        assess_production_native_step_selection(
            plan=plan(run_id="independent-workflow"), registered=(binding(),),
            selected=(replace(binding(), execution_uid=123),),
        )


def test_one_scheduler_job_cannot_be_shared_by_distinct_attempts() -> None:
    with pytest.raises(ProductionNativeRunRegistryError):
        assess_production_native_step_selection(
            plan=plan(run_id="independent-workflow"),
            registered=(binding(), binding(attempt=2)), selected=(binding(),),
        )


def test_registry_inventory_and_cli_expose_omitted_steps_without_writing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    import json
    from src.ambit.production_native_step_coverage_cli import main
    store = registry(tmp_path)
    frozen = store.register(plan(run_id="independent-workflow"))
    for step in (0, 1):
        value = binding(step=step)
        store.bind(run_id=value.run_id, attempt_ordinal=value.attempt_ordinal,
                   cluster_name=value.cluster_name, job_id=value.job_id,
                   step_number=step, execution_uid=value.execution_uid,
                   allocated_nodes=value.allocated_nodes, expected_task_count=value.expected_task_count,
                   observed_at_utc=frozen.created_at_utc)
    root = tmp_path / "registry"
    before = {path.relative_to(root): path.read_bytes() for path in root.rglob("*.json")}
    readonly = ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid(), read_only=True)
    assert tuple(item.step_number for item in readonly.load_bindings(frozen.run_id)) == (0, 1)
    args = ["--registry-root", str(root), "--run-id", frozen.run_id, "--selected-step", "1:0"]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["registered_step_count"] == 2
    assert result["all_registered_steps_selected"] is False
    assert main([*args, "--selected-step", "1:9"]) == 65
    rejected = capsys.readouterr()
    assert rejected.out == ""
    assert rejected.err == "ambit-native-step-coverage: selected step is not registered\n"
    assert main([*args, "--selected-step", "invalid"]) == 65
    malformed = capsys.readouterr()
    assert malformed.out == ""
    assert "step selector must be ATTEMPT:STEP" in malformed.err
    after = {path.relative_to(root): path.read_bytes() for path in root.rglob("*.json")}
    assert before == after
    with pytest.raises(ProductionNativeRunRegistryError, match="read-only"):
        readonly.register(frozen)


def test_readonly_registry_does_not_create_missing_subdirectories(tmp_path: Path) -> None:
    root = tmp_path / "empty-registry"
    root.mkdir(mode=0o700)
    with pytest.raises(ProductionNativeRunRegistryError):
        ProductionNativeRunRegistry(root=root, trusted_uid=os.getuid(), read_only=True)
    assert list(root.iterdir()) == []


def test_cli_reports_registry_errors_without_creating_directories(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    from src.ambit.production_native_step_coverage_cli import main
    root = tmp_path / "empty-registry"
    root.mkdir(mode=0o700)
    assert main(["--registry-root", str(root), "--run-id", "independent-workflow"]) == 65
    result = capsys.readouterr()
    assert result.out == ""
    assert "ambit-native-step-coverage: registry directory is invalid" in result.err
    assert list(root.iterdir()) == []
