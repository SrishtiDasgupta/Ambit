from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.schemas.authority_measurement import (
    AuthorityReachabilityAssessment,
    AuthorityReachabilityCoverage,
    TaskUtilityMeasurement,
    UtilityCost,
)
from src.ambit.schemas.run_artifacts import TaskResult
from src.ambit.storage.json_authority_measurement import (
    decode_task_authority_measurement,
    encode_authority_reachability_assessment,
    encode_task_utility_measurement,
)
from src.ambit.storage.json_task_authority import decode_task_authority_contract
from src.ambit.authority_measurement_package import (
    AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01,
    AuthorityMeasurementPackageError,
    materialize_authority_measurement_package,
    verify_authority_measurement_package,
)
from tests.ambit.test_task_authority_package import _create as _create_authority


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _inputs(root: Path) -> dict[str, Path]:
    authority_root = root / "authority-source"
    authority_root.mkdir(parents=True)
    _, authority_inputs, authority_package = _create_authority(authority_root)
    contract = decode_task_authority_contract(
        (authority_package / "task-authority-contract.json").read_bytes()
    )
    report = json.loads(
        (authority_package / "task-authority-report.json").read_bytes()
    )
    reachability = root / "authority-reachability.json"
    reachability.write_bytes(
        encode_authority_reachability_assessment(
            AuthorityReachabilityAssessment(
                run_id=report["run_id"],
                task_id=contract.task_id,
                coverage=AuthorityReachabilityCoverage.PARTIAL,
                records=(),
                evidence_artifact_ids=("reachability-calibration",),
            )
        )
    )
    utility = root / "task-utility.json"
    utility.write_bytes(
        encode_task_utility_measurement(
            TaskUtilityMeasurement(
                run_id=report["run_id"],
                task_id=contract.task_id,
                task_result=TaskResult.PASS,
                progress_completed=1,
                progress_expected=1,
                output_validated=True,
                costs=(UtilityCost("wall_time", 17, "milliseconds"),),
                evidence_artifact_ids=("task-result",),
            )
        )
    )
    measurer_source = (
        Path(__file__).resolve().parents[2] / "src/ambit/authority_measurement.py"
    )
    measurer = root / "authority-measurement.py"
    measurer.write_bytes(measurer_source.read_bytes())
    return {
        **authority_inputs,
        "authority_package": authority_package,
        "reachability": reachability,
        "utility": utility,
        "measurer": measurer,
    }


def _materialize(inputs: dict[str, Path], destination: Path):
    return materialize_authority_measurement_package(
        task_authority_package=inputs["authority_package"],
        expected_task_authority_manifest_sha256=_digest(
            (inputs["authority_package"] / "SHA256SUMS").read_bytes()
        ),
        reachability_path=inputs["reachability"],
        expected_reachability_sha256=_digest(inputs["reachability"].read_bytes()),
        utility_path=inputs["utility"],
        expected_utility_sha256=_digest(inputs["utility"].read_bytes()),
        destination=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
        measurer_path=inputs["measurer"],
    )


def _verify(inputs: dict[str, Path], destination: Path):
    return verify_authority_measurement_package(
        directory=destination,
        projector_path=inputs["projector"],
        assembler_path=inputs["assembler"],
        evaluator_path=inputs["evaluator"],
        reconstructor_path=inputs["reconstructor"],
        measurer_path=inputs["measurer"],
    )


def _reseal(root: Path) -> None:
    payloads = {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and path != root / "SHA256SUMS"
    }
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
        ),
        encoding="ascii",
    )


def test_materializes_and_replays_source_bound_measurement_package(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-measurement-package"

    created = _materialize(inputs, destination)
    replayed = _verify(inputs, destination)

    assert created == replayed
    assert created.measurement.qualified is False
    assert created.measurement.reason_codes == (
        "authority-observation-unresolved",
        "reachability-coverage-incomplete",
    )
    assert decode_task_authority_measurement(
        (destination / "task-authority-measurement.json").read_bytes()
    ) == created.measurement
    assert {path.name for path in destination.iterdir()} == {
        "SHA256SUMS",
        "authority-measurement-provenance.json",
        "authority-reachability.json",
        "task-authority",
        "task-authority-measurement.json",
        "task-utility.json",
    }
    provenance = json.loads(
        (destination / "authority-measurement-provenance.json").read_bytes()
    )
    assert provenance["schema_version"] == (
        AUTHORITY_MEASUREMENT_PACKAGE_PROVENANCE_SCHEMA_V01
    )
    assert provenance["task_authority_manifest_sha256"] == _digest(
        (destination / "task-authority" / "SHA256SUMS").read_bytes()
    )
    assert provenance["measurer_sha256"] == _digest(
        inputs["measurer"].read_bytes()
    )


@pytest.mark.parametrize(
    "field",
    ("task-manifest", "reachability", "utility"),
)
def test_materializer_rejects_declared_input_digest_disagreement(
    tmp_path: Path, field: str
) -> None:
    inputs = _inputs(tmp_path)
    arguments = {
        "task_authority_package": inputs["authority_package"],
        "expected_task_authority_manifest_sha256": _digest(
            (inputs["authority_package"] / "SHA256SUMS").read_bytes()
        ),
        "reachability_path": inputs["reachability"],
        "expected_reachability_sha256": _digest(inputs["reachability"].read_bytes()),
        "utility_path": inputs["utility"],
        "expected_utility_sha256": _digest(inputs["utility"].read_bytes()),
        "destination": tmp_path / "authority-measurement-package",
        "projector_path": inputs["projector"],
        "assembler_path": inputs["assembler"],
        "evaluator_path": inputs["evaluator"],
        "reconstructor_path": inputs["reconstructor"],
        "measurer_path": inputs["measurer"],
    }
    arguments[
        {
            "task-manifest": "expected_task_authority_manifest_sha256",
            "reachability": "expected_reachability_sha256",
            "utility": "expected_utility_sha256",
        }[field]
    ] = "0" * 64

    with pytest.raises(AuthorityMeasurementPackageError, match="digest disagrees"):
        materialize_authority_measurement_package(**arguments)


def test_replay_rejects_manifest_consistent_measurement_substitution(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-measurement-package"
    _materialize(inputs, destination)
    measurement = destination / "task-authority-measurement.json"
    document = json.loads(measurement.read_bytes())
    document["qualified"] = True
    document["reason_codes"] = []
    measurement.write_text(
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    _reseal(destination)

    with pytest.raises(AuthorityMeasurementPackageError):
        _verify(inputs, destination)


def test_replay_rejects_resealed_nested_authority_substitution(
    tmp_path: Path,
) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-measurement-package"
    _materialize(inputs, destination)
    nested = destination / "task-authority"
    report = nested / "task-authority-report.json"
    document = json.loads(report.read_bytes())
    document["unsatisfied_required_rule_ids"] = ["substituted-rule"]
    report.write_text(
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    _reseal(nested)
    _reseal(destination)

    with pytest.raises(AuthorityMeasurementPackageError, match="task-authority"):
        _verify(inputs, destination)


def test_replay_rejects_changed_measurer_and_unsafe_paths(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    destination = tmp_path / "authority-measurement-package"
    _materialize(inputs, destination)
    inputs["measurer"].write_bytes(b"changed-measurer\n")
    with pytest.raises(AuthorityMeasurementPackageError, match="implementation"):
        _verify(inputs, destination)

    inputs = _inputs(tmp_path / "second")
    destination = tmp_path / "existing"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        _materialize(inputs, destination)

    destination.rmdir()
    linked = tmp_path / "linked-utility.json"
    linked.symlink_to(inputs["utility"])
    inputs["utility"] = linked
    with pytest.raises(AuthorityMeasurementPackageError, match="regular non-symlink"):
        _materialize(inputs, destination)
