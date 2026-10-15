from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.storage.json_task_authority import (
    encode_authority_bindings,
    encode_authority_observations,
    encode_task_authority_contract,
    decode_task_authority_report,
)
from src.ambit.task_authority_package import (
    TaskAuthorityPackageError,
    materialize_task_authority_package,
    verify_task_authority_package,
)
from src.ambit.workflow_state_package import materialize_workflow_state_package
from tests.ambit.test_task_authority import bindings, contract, observation
from tests.ambit.test_workflow_state_package import _source
from tests.ambit.test_workflow_state_reconstruction import CLOCK, HOST, RUN_ID


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path) -> dict[str, Path]:
    state_source, reconstructor = _source(root)
    state_package = root / "workflow-state-source"
    materialize_workflow_state_package(
        source_stream=state_source,
        expected_source_sha256=hashlib.sha256(
            state_source.read_bytes()
        ).hexdigest(),
        destination=state_package,
        run_id=RUN_ID,
        clock_domain_id=CLOCK,
        reconstructor_path=reconstructor,
    )
    contract_path = root / "task-authority-contract.json"
    contract_path.write_bytes(encode_task_authority_contract(contract()))
    bindings_path = root / "authority-bindings.json"
    bindings_path.write_bytes(
        encode_authority_bindings(replace(bindings(), run_id=RUN_ID))
    )
    observations_path = root / "authority-observations.jsonl"
    observations_path.write_bytes(
        encode_authority_observations(
            (
                replace(
                    observation(),
                    run_id=RUN_ID,
                    source_host=HOST,
                    clock_domain_id=CLOCK,
                ),
            )
        )
    )
    evaluator = root / "task-authority-evaluator.py"
    evaluator.write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/task_authority_evaluator.py"
        ).read_bytes()
    )
    return {
        "contract": contract_path,
        "bindings": bindings_path,
        "observations": observations_path,
        "state_package": state_package,
        "reconstructor": reconstructor,
        "evaluator": evaluator,
    }


def _create(root: Path):
    inputs = _inputs(root)
    destination = root / "task-authority-package"
    package = materialize_task_authority_package(
        contract_path=inputs["contract"],
        bindings_path=inputs["bindings"],
        observations_path=inputs["observations"],
        workflow_state_package=inputs["state_package"],
        destination=destination,
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )
    return package, inputs, destination


def test_materializes_and_replays_complete_source_bound_authority_package(
    tmp_path: Path,
) -> None:
    created, inputs, destination = _create(tmp_path)
    replayed = verify_task_authority_package(
        directory=destination,
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )

    assert created == replayed
    assert created.report.unsatisfied_required_rule_ids == ()
    assert decode_task_authority_report(
        (destination / "task-authority-report.json").read_bytes()
    ) == created.report
    assert {path.name for path in destination.iterdir()} == {
        "SHA256SUMS",
        "authority-bindings.json",
        "authority-evaluation-provenance.json",
        "authority-observations.jsonl",
        "task-authority-contract.json",
        "task-authority-report.json",
        "workflow-state",
    }
    assert {path.name for path in (destination / "workflow-state").iterdir()} == {
        "SHA256SUMS",
        "state-records.jsonl",
        "workflow-state-provenance.json",
        "workflow-state-timeline.json",
    }
    provenance = json.loads(
        (destination / "authority-evaluation-provenance.json").read_bytes()
    )
    assert provenance["evaluator_sha256"] == _digest(
        inputs["evaluator"].read_bytes()
    )
    assert provenance["reconstructor_sha256"] == _digest(
        inputs["reconstructor"].read_bytes()
    )


def test_replay_rejects_manifest_consistent_report_substitution(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    report = destination / "task-authority-report.json"
    report_document = json.loads(report.read_bytes())
    report_document["unsatisfied_required_rule_ids"] = ["read-input"]
    report.write_bytes(
        (
            json.dumps(report_document, sort_keys=True, separators=(",", ":"))
            + "\n"
        ).encode()
    )
    payloads = {
        path.relative_to(destination).as_posix(): path.read_bytes()
        for path in destination.rglob("*")
        if path.is_file() and path != destination / "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
        ),
        encoding="ascii",
    )

    with pytest.raises(TaskAuthorityPackageError):
        verify_task_authority_package(
            directory=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_replay_rejects_changed_evaluator_or_reconstructor(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    inputs["evaluator"].write_bytes(b"changed-evaluator\n")
    with pytest.raises(TaskAuthorityPackageError):
        verify_task_authority_package(
            directory=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )

    inputs["evaluator"].write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/task_authority_evaluator.py"
        ).read_bytes()
    )
    inputs["reconstructor"].write_bytes(b"changed-reconstructor\n")
    with pytest.raises(TaskAuthorityPackageError):
        verify_task_authority_package(
            directory=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_materializer_rejects_claimed_evaluator_that_is_not_loaded(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    inputs["evaluator"].write_bytes(b"not-the-loaded-authority-evaluator\n")

    with pytest.raises(TaskAuthorityPackageError, match="loaded implementation"):
        materialize_task_authority_package(
            contract_path=inputs["contract"],
            bindings_path=inputs["bindings"],
            observations_path=inputs["observations"],
            workflow_state_package=inputs["state_package"],
            destination=tmp_path / "task-authority-package",
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_materializer_rejects_existing_destination_and_symlink_input(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "task-authority-package"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_task_authority_package(
            contract_path=inputs["contract"],
            bindings_path=inputs["bindings"],
            observations_path=inputs["observations"],
            workflow_state_package=inputs["state_package"],
            destination=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )

    destination.rmdir()
    partial = destination.with_name(f"{destination.name}.partial")
    partial.mkdir()
    with pytest.raises(FileExistsError):
        materialize_task_authority_package(
            contract_path=inputs["contract"],
            bindings_path=inputs["bindings"],
            observations_path=inputs["observations"],
            workflow_state_package=inputs["state_package"],
            destination=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )
    partial.rmdir()
    linked_contract = tmp_path / "linked-contract.json"
    linked_contract.symlink_to(inputs["contract"])
    with pytest.raises(TaskAuthorityPackageError):
        materialize_task_authority_package(
            contract_path=linked_contract,
            bindings_path=inputs["bindings"],
            observations_path=inputs["observations"],
            workflow_state_package=inputs["state_package"],
            destination=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_replay_rejects_extra_outer_or_nested_entry(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    (destination / "invented.json").write_text("{}\n")
    with pytest.raises(TaskAuthorityPackageError, match="file set"):
        verify_task_authority_package(
            directory=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )

    (destination / "invented.json").unlink()
    (destination / "workflow-state" / "invented.json").write_text("{}\n")
    with pytest.raises(TaskAuthorityPackageError, match="workflow state"):
        verify_task_authority_package(
            directory=destination,
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_materializer_rejects_cross_run_observation(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    payload = inputs["observations"].read_bytes().replace(
        RUN_ID.encode(), b"run-production-999"
    )
    inputs["observations"].write_bytes(payload)
    with pytest.raises(TaskAuthorityPackageError, match="authority evaluation failed"):
        materialize_task_authority_package(
            contract_path=inputs["contract"],
            bindings_path=inputs["bindings"],
            observations_path=inputs["observations"],
            workflow_state_package=inputs["state_package"],
            destination=tmp_path / "task-authority-package",
            evaluator_path=inputs["evaluator"],
            reconstructor_path=inputs["reconstructor"],
        )


def test_empty_observation_stream_replays_with_required_rule_unsatisfied(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    inputs["observations"].write_bytes(b"")
    destination = tmp_path / "empty-authority-package"
    created = materialize_task_authority_package(
        contract_path=inputs["contract"],
        bindings_path=inputs["bindings"],
        observations_path=inputs["observations"],
        workflow_state_package=inputs["state_package"],
        destination=destination,
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )
    assert created.report.classifications == ()
    assert created.report.unsatisfied_required_rule_ids == ("read-input",)
    assert verify_task_authority_package(
        directory=destination,
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    ) == created
