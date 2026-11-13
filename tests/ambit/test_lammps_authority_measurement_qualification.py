from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.lammps_authority_measurement_qualification as qualification


TASK_ID = "task:lammps-lj-recovery:v2"
EPOCH = "compatibility-sha256:" + "a" * 64


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sources(root: Path) -> tuple[Path, Path, dict[str, Path]]:
    measurement = root / "measurement"
    task = measurement / "task-authority"
    task.mkdir(parents=True)
    (measurement / "SHA256SUMS").write_bytes(b"measurement manifest\n")
    (task / "SHA256SUMS").write_bytes(b"task manifest\n")
    (measurement / "authority-reachability.json").write_bytes(b"reachability\n")
    (measurement / "task-utility.json").write_bytes(b"utility\n")
    compatibility = root / "compatibility-manifest.json"
    compatibility.write_bytes(b"compatibility\n")
    controls = {}
    for name in ("projector", "assembler", "evaluator", "reconstructor", "measurer"):
        path = root / f"{name}.py"
        path.write_text(f"# {name}\n", encoding="utf-8")
        controls[name] = path
    return measurement, compatibility, controls


def _patch_replay(monkeypatch: pytest.MonkeyPatch, *, qualified: bool = True) -> None:
    measurement = SimpleNamespace(
        run_id="lammps-measurement-run-1",
        task_id=TASK_ID,
        qualified=qualified,
        reachability_coverage=SimpleNamespace(value="complete"),
        permitted_authority=(1, 2),
        reachable_authority=(1, 2),
        attempted_authority=(1,),
        exercised_authority=(1,),
        attempted_excess=(), exercised_excess=(), blocked_excess=(),
        contract_violation_record_ids=(), limit_exceeded_record_ids=(),
        unknown_outcome_record_ids=(), unresolved_observation_record_ids=(),
        reason_codes=() if qualified else ("authority-observation-unresolved",),
        utility=SimpleNamespace(
            task_result=SimpleNamespace(value="pass"),
            output_validated=True,
        ),
    )
    monkeypatch.setattr(
        qualification,
        "verify_authority_measurement_package",
        lambda **_: SimpleNamespace(measurement=measurement),
    )
    monkeypatch.setattr(
        qualification,
        "decode_compatibility_manifest",
        lambda _: SimpleNamespace(compatibility_epoch_id=EPOCH),
    )


def test_creates_and_replays_exact_lammps_measurement_qualification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_replay(monkeypatch)
    measurement, compatibility, controls = _sources(tmp_path)
    destination = tmp_path / "lammps-authority-measurement-qualification-20261102-001"

    created = qualification.create_lammps_authority_measurement_qualification(
        qualification_id=destination.name,
        measurement_package=measurement,
        compatibility_manifest=compatibility,
        expected_compatibility_manifest_sha256=_digest(compatibility.read_bytes()),
        expected_compatibility_epoch=EPOCH,
        expected_run_id="lammps-measurement-run-1",
        destination=destination,
        **{f"{name}_path": path for name, path in controls.items()},
    )
    replayed = qualification.verify_lammps_authority_measurement_qualification(
        destination=destination,
        **{f"{name}_path": path for name, path in controls.items()},
    )

    assert created == replayed
    assert created["schema_version"] == (
        "ambit.lammps-authority-measurement-qualification/v0.2"
    )
    assert created["status"] == "authority-measurement-qualified"
    assert created['contract_violation_observations'] == 0
    assert created['unknown_outcome_observations'] == 0
    assert created["task_id"] == TASK_ID
    assert created["compatibility_epoch"] == EPOCH
    assert created["measurement_manifest_sha256"] == _digest(
        (measurement / "SHA256SUMS").read_bytes()
    )
    assert set(path.name for path in destination.iterdir()) == {
        "SHA256SUMS",
        "qualification.json",
        "source-binding.json",
    }
    assert json.loads((destination / "qualification.json").read_bytes()) == created


def test_rejects_an_unqualified_measurement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_replay(monkeypatch, qualified=False)
    measurement, compatibility, controls = _sources(tmp_path)
    destination = tmp_path / "lammps-authority-measurement-qualification-20261102-002"

    with pytest.raises(
        qualification.LammpsAuthorityMeasurementQualificationError,
        match="not qualified",
    ):
        qualification.create_lammps_authority_measurement_qualification(
            qualification_id=destination.name,
            measurement_package=measurement,
            compatibility_manifest=compatibility,
            expected_compatibility_manifest_sha256=_digest(compatibility.read_bytes()),
            expected_compatibility_epoch=EPOCH,
            expected_run_id="lammps-measurement-run-1",
            destination=destination,
            **{f"{name}_path": path for name, path in controls.items()},
        )

