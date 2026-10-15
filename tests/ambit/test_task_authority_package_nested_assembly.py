from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_assembly_package import (
    materialize_authority_observation_assembly,
)
from src.ambit.storage.json_task_authority import (
    encode_authority_bindings,
    encode_task_authority_contract,
)
from src.ambit.storage.jsonl_canonical_records import (
    read_canonical_record_stream,
    write_canonical_record_stream,
)
from src.ambit.task_authority_package import (
    TaskAuthorityPackageError,
    materialize_task_authority_package,
    verify_task_authority_package,
)
from src.ambit.workflow_state_package import materialize_workflow_state_package
from tests.ambit.test_authority_observation_assembly_package import (
    _assembler_path,
    _projection_roots,
)
from tests.ambit.test_filesystem_operation_normalizer import RUN_ID
from tests.ambit.test_task_authority import bindings, contract
from tests.ambit.test_workflow_state_package import _source
from tests.ambit.test_workflow_state_reconstruction import (
    CLOCK,
    RUN_ID as WORKFLOW_RUN_ID,
)


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path) -> dict[str, Path]:
    projections, projector = _projection_roots(root)
    assembly = root / "authority-observation-assembly"
    materialize_authority_observation_assembly(
        canonical_projection=projections["canonical"],
        filesystem_projection=projections["filesystem"],
        network_projection=projections["network"],
        destination=assembly,
        projector_path=projector,
        assembler_path=_assembler_path(),
    )

    original_state, reconstructor = _source(root)
    records = read_canonical_record_stream(
        original_state,
        expected_run_id=WORKFLOW_RUN_ID,
    )
    state_source = root / "assembly-run-state-records.jsonl"
    write_canonical_record_stream(
        state_source,
        tuple(
            replace(item, envelope=replace(item.envelope, run_id=RUN_ID))
            for item in records
        ),
        expected_run_id=RUN_ID,
    )
    workflow = root / "workflow-state-package"
    materialize_workflow_state_package(
        source_stream=state_source,
        expected_source_sha256=_digest(state_source.read_bytes()),
        destination=workflow,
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
    evaluator_source = (
        Path(__file__).resolve().parents[2]
        / "src/ambit/task_authority_evaluator.py"
    )
    evaluator = root / "task-authority-evaluator.py"
    evaluator.write_bytes(evaluator_source.read_bytes())
    return {
        "assembly": assembly,
        "projector": projector,
        "assembler": _assembler_path(),
        "contract": contract_path,
        "bindings": bindings_path,
        "workflow": workflow,
        "evaluator": evaluator,
        "reconstructor": reconstructor,
    }


def _materialize(root: Path) -> tuple[dict[str, Path], Path]:
    inputs = _inputs(root)
    destination = root / "task-authority-package"
    materialize_task_authority_package(
        contract_path=inputs["contract"],
        bindings_path=inputs["bindings"],
        observation_assembly_package=inputs["assembly"],
        expected_observations_sha256=_digest(
            (inputs["assembly"] / "authority-observations.jsonl").read_bytes()
        ),
        expected_observation_assembly_manifest_sha256=_digest(
            (inputs["assembly"] / "SHA256SUMS").read_bytes()
        ),
        workflow_state_package=inputs["workflow"],
        destination=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )
    return inputs, destination


def _verify(inputs: dict[str, Path], destination: Path) -> None:
    verify_task_authority_package(
        directory=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
    )


def _rewrite_root_manifest(destination: Path) -> None:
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


def test_package_nests_and_replays_complete_observation_assembly(
    tmp_path: Path,
) -> None:
    inputs, destination = _materialize(tmp_path)

    _verify(inputs, destination)
    nested = destination / "authority-observation-assembly"
    assert (nested / "source" / "canonical" / "SHA256SUMS").is_file()
    assert (nested / "source" / "filesystem" / "SHA256SUMS").is_file()
    assert (nested / "source" / "network" / "SHA256SUMS").is_file()
    assert (destination / "authority-observations.jsonl").read_bytes() == (
        nested / "authority-observations.jsonl"
    ).read_bytes()
    provenance = json.loads(
        (destination / "authority-evaluation-provenance.json").read_bytes()
    )
    assert provenance["observation_source_manifest_sha256"] == _digest(
        (nested / "SHA256SUMS").read_bytes()
    )


def test_replay_rejects_manifest_consistent_nested_assembly_substitution(
    tmp_path: Path,
) -> None:
    inputs, destination = _materialize(tmp_path)
    nested_observations = (
        destination
        / "authority-observation-assembly"
        / "authority-observations.jsonl"
    )
    nested_observations.write_bytes(
        nested_observations.read_bytes().replace(
            b'"succeeded":true', b'"succeeded":false', 1
        )
    )
    nested = destination / "authority-observation-assembly"
    nested_payloads = {
        path.relative_to(nested).as_posix(): path.read_bytes()
        for path in nested.rglob("*")
        if path.is_file() and path != nested / "SHA256SUMS"
    }
    (nested / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(nested_payloads[name])}  {name}\n"
            for name in sorted(nested_payloads)
        ),
        encoding="ascii",
    )
    _rewrite_root_manifest(destination)

    with pytest.raises(TaskAuthorityPackageError, match="assembly"):
        _verify(inputs, destination)
