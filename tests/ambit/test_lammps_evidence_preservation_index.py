from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.lammps_evidence_preservation_index as index
from src.ambit.production_evidence_preservation import (
    VerifiedProductionEvidencePreservation,
)


DIRECT = {
    "task-fixture": "lammps-task-fixture",
    "mpi-runtime": "lammps-mpi-runtime",
    "native-lifecycle": "lammps-native-lifecycle",
    "portable-verification": "lammps-portable-verification",
}
BINDINGS = (
    "deterministic-controller",
    "controller-authority-negative",
    "deterministic-concurrency",
    "agent-nominal",
    "agent-recovery",
    "agent-interruption",
    "agent-concurrency",
)


def _sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    direct = {role: tmp_path / f"preserved-{role}" for role in DIRECT}
    bindings = {role: tmp_path / f"binding-{role}" for role in BINDINGS}
    for path in (*direct.values(), *bindings.values()):
        path.mkdir()

    def preserved(root: Path, kind: str, run_id: str):
        sequence = sorted(DIRECT).index(next(role for role, path in direct.items() if path == root))
        return VerifiedProductionEvidencePreservation(
            root, kind, run_id, "white-lion-node3", f"{sequence + 5:064x}",
            f"{sequence + 1:064x}", f"{sequence + 9:064x}", 3,
        )

    def bound(root: Path):
        role = next(role for role, path in bindings.items() if path == root)
        sequence = BINDINGS.index(role) + 20
        counts = {
            "deterministic-controller": 2,
            "controller-authority-negative": 1,
            "deterministic-concurrency": 2,
            "agent-nominal": 1,
            "agent-recovery": 1,
            "agent-interruption": 1,
            "agent-concurrency": 3,
        }
        receipt = {
            "role": role,
            "qualification_preservation_source_manifest_sha256": f"{sequence:064x}",
            "qualification_preservation_archive_sha256": f"{sequence + 20:064x}",
            "qualification_preservation_manifest_sha256": f"{sequence + 40:064x}",
            "controller_records": [
                {
                    "preservation_source_manifest_sha256": f"{100 + sequence * 10 + item:064x}",
                    "preservation_archive_sha256": f"{200 + sequence * 10 + item:064x}",
                    "preservation_manifest_sha256": f"{300 + sequence * 10 + item:064x}",
                }
                for item in range(counts[role])
            ],
        }
        return SimpleNamespace(receipt=receipt)

    monkeypatch.setattr(index, "verify_production_evidence_preservation", preserved)
    monkeypatch.setattr(index, "verify_lammps_controller_evidence_binding", bound)
    return direct, bindings


def test_materializes_and_replays_complete_preservation_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    direct, bindings = _sources(tmp_path, monkeypatch)
    destination = tmp_path / "lammps-evidence-preservation-index-20261102-001"
    result = index.create_lammps_evidence_preservation_index(
        qualification_id="lammps-evidence-preservation-index-20261102-001",
        direct_preservations=direct,
        controller_bindings=bindings,
        destination=destination,
    )
    assert result["status"] == "preservation-complete"
    assert len(result["source_manifest_sha256s"]) == 22
    assert len(result["archive_sha256s"]) == 22
    assert index.verify_lammps_evidence_preservation_index(destination) == result


def test_rejects_missing_role(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    direct, bindings = _sources(tmp_path, monkeypatch)
    direct.pop("portable-verification")
    with pytest.raises(index.LammpsEvidencePreservationIndexError, match="roles"):
        index.create_lammps_evidence_preservation_index(
            qualification_id="lammps-evidence-preservation-index-20261102-002",
            direct_preservations=direct,
            controller_bindings=bindings,
            destination=tmp_path / "lammps-evidence-preservation-index-20261102-002",
        )


def test_rejects_duplicate_preservation_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    direct, bindings = _sources(tmp_path, monkeypatch)

    def duplicate(root: Path, kind: str, run_id: str):
        return VerifiedProductionEvidencePreservation(
            root, kind, run_id, "white-lion-node3", "a" * 64,
            "b" * 64, "c" * 64, 3,
        )

    monkeypatch.setattr(index, "verify_production_evidence_preservation", duplicate)
    with pytest.raises(index.LammpsEvidencePreservationIndexError, match="distinct"):
        index.create_lammps_evidence_preservation_index(
            qualification_id="lammps-evidence-preservation-index-20261102-003",
            direct_preservations=direct,
            controller_bindings=bindings,
            destination=tmp_path / "lammps-evidence-preservation-index-20261102-003",
        )
