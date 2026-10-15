from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.storage.json_task_authority import decode_task_authority_report
from src.ambit.task_authority_package import (
    TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03,
    TaskAuthorityPackageError,
    materialize_task_authority_package,
    verify_task_authority_package,
)
from tests.ambit.test_task_authority_package_nested_assembly import (
    _inputs as _nested_inputs,
)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path) -> dict[str, Path]:
    inputs = _nested_inputs(root)
    return {
        **inputs,
        "observations": inputs["assembly"] / "authority-observations.jsonl",
        "state_package": inputs["workflow"],
    }


def _materialize(
    inputs: dict[str, Path],
    destination: Path,
    *,
    observations_sha256: str | None = None,
    assembly_manifest_sha256: str | None = None,
):
    return materialize_task_authority_package(
        contract_path=inputs["contract"],
        bindings_path=inputs["bindings"],
        observation_assembly_package=inputs["assembly"],
        expected_observations_sha256=(
            observations_sha256
            or _digest(inputs["observations"].read_bytes())
        ),
        expected_observation_assembly_manifest_sha256=(
            assembly_manifest_sha256
            or _digest((inputs["assembly"] / "SHA256SUMS").read_bytes())
        ),
        workflow_state_package=inputs["state_package"],
        destination=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )


def _verify(inputs: dict[str, Path], destination: Path):
    return verify_task_authority_package(
        directory=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )


def _create(root: Path):
    inputs = _inputs(root)
    destination = root / "task-authority-package"
    package = _materialize(inputs, destination)
    return package, inputs, destination


def test_materializes_and_replays_complete_source_bound_authority_package(
    tmp_path: Path,
) -> None:
    created, inputs, destination = _create(tmp_path)
    replayed = _verify(inputs, destination)

    assert created == replayed
    assert len(created.report.classifications) == 3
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
        "authority-observation-assembly",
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
    assert provenance["schema_version"] == (
        TASK_AUTHORITY_PACKAGE_PROVENANCE_SCHEMA_V03
    )
    assert provenance["evaluator_sha256"] == _digest(
        inputs["evaluator"].read_bytes()
    )
    assert (
        provenance["observation_source_manifest_sha256"]
        == _digest((inputs["assembly"] / "SHA256SUMS").read_bytes())
    )
    assert provenance["reconstructor_sha256"] == _digest(
        inputs["reconstructor"].read_bytes()
    )


def test_replay_rejects_manifest_consistent_report_substitution(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    report = destination / "task-authority-report.json"
    report_document = json.loads(report.read_bytes())
    report_document["unsatisfied_required_rule_ids"] = (
        []
        if report_document["unsatisfied_required_rule_ids"]
        else ["read-input"]
    )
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
        _verify(inputs, destination)


def test_replay_rejects_changed_evaluator_or_reconstructor(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    inputs["evaluator"].write_bytes(b"changed-evaluator\n")
    with pytest.raises(TaskAuthorityPackageError):
        _verify(inputs, destination)

    inputs["evaluator"].write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/task_authority_evaluator.py"
        ).read_bytes()
    )
    inputs["reconstructor"].write_bytes(b"changed-reconstructor\n")
    with pytest.raises(TaskAuthorityPackageError):
        _verify(inputs, destination)


def test_materializer_rejects_claimed_evaluator_that_is_not_loaded(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    inputs["evaluator"].write_bytes(b"not-the-loaded-authority-evaluator\n")

    with pytest.raises(TaskAuthorityPackageError, match="loaded implementation"):
        _materialize(inputs, tmp_path / "task-authority-package")


def test_materializer_rejects_existing_destination_and_symlink_input(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "task-authority-package"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        _materialize(inputs, destination)

    destination.rmdir()
    partial = destination.with_name(f"{destination.name}.partial")
    partial.mkdir()
    with pytest.raises(FileExistsError):
        _materialize(inputs, destination)
    partial.rmdir()
    linked_contract = tmp_path / "linked-contract.json"
    linked_contract.symlink_to(inputs["contract"])
    inputs["contract"] = linked_contract
    with pytest.raises(TaskAuthorityPackageError):
        _materialize(inputs, destination)


def test_replay_rejects_extra_outer_or_nested_entry(tmp_path: Path) -> None:
    _, inputs, destination = _create(tmp_path)
    (destination / "invented.json").write_text("{}\n")
    with pytest.raises(TaskAuthorityPackageError, match="file set"):
        _verify(inputs, destination)

    (destination / "invented.json").unlink()
    (destination / "workflow-state" / "invented.json").write_text("{}\n")
    with pytest.raises(TaskAuthorityPackageError, match="workflow state"):
        _verify(inputs, destination)


def test_materializer_rejects_substituted_assembled_observation(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    payload = inputs["observations"].read_bytes().replace(
        b'"succeeded":true', b'"succeeded":false', 1
    )
    inputs["observations"].write_bytes(payload)
    with pytest.raises(TaskAuthorityPackageError, match="assembly"):
        _materialize(inputs, tmp_path / "task-authority-package")


def test_materializer_rejects_observation_read_digest_disagreement(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)

    with pytest.raises(TaskAuthorityPackageError, match="stream digest disagrees"):
        _materialize(
            inputs,
            tmp_path / "task-authority-package",
            observations_sha256="0" * 64,
        )


def test_materializer_rejects_assembly_manifest_digest_disagreement(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    with pytest.raises(TaskAuthorityPackageError, match="manifest digest disagrees"):
        _materialize(
            inputs,
            tmp_path / "task-authority-package",
            assembly_manifest_sha256="0" * 64,
        )
