from __future__ import annotations

import hashlib
import json
import base64
from pathlib import Path

import pytest

from src.ambit.lammps_controller_evidence_binding import (
    LammpsControllerEvidenceBindingError,
    LammpsControllerRecordBindingSource,
    materialize_lammps_controller_evidence_binding,
    verify_lammps_controller_evidence_binding,
)
from src.ambit.production_evidence_preservation import (
    VerifiedProductionEvidencePreservation,
)
from tests.ambit.test_lammps_experiment_epoch_admission import (
    _complete_evidence,
)


def _manifest(root: Path) -> str:
    files = sorted(path for path in root.iterdir() if path.is_file())
    payload = "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in files
    ).encode("ascii")
    (root / "SHA256SUMS").write_bytes(payload)
    return hashlib.sha256(payload).hexdigest()


def _preserved(
    root: Path,
    source_digest: str,
    *,
    evidence_kind: str,
) -> VerifiedProductionEvidencePreservation:
    return VerifiedProductionEvidencePreservation(
        root=root,
        evidence_kind=evidence_kind,
        run_id=root.name,
        node_name="white-lion-node3",
        archive_sha256="a" * 64,
        source_manifest_sha256=source_digest,
        preservation_manifest_sha256="b" * 64,
        archived_files=2,
    )


def test_binding_replays_sources_and_publishes_self_verifying_receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, evidence = _complete_evidence()
    wrapped = json.loads(evidence["agent-nominal"])
    qualification = json.loads(
        base64.b64decode(wrapped["qualification_payload_base64"])
    )
    record_root = tmp_path / "controller"
    record_root.mkdir()
    (record_root / "controller-result.json").write_bytes(b"{}\n")
    record_digest = _manifest(record_root)
    qualification["controller_manifest_sha256"] = record_digest
    qualification_root = tmp_path / "qualification"
    qualification_root.mkdir()
    qualification_payload = (
        json.dumps(qualification, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    (qualification_root / "qualification.json").write_bytes(qualification_payload)
    qualification_digest = _manifest(qualification_root)
    qualification_preservation = tmp_path / "qualification-preservation"
    record_preservation = tmp_path / "record-preservation"
    qualification_preservation.mkdir()
    record_preservation.mkdir()

    def fake_preservation(root: Path, kind: str, run_id: str) -> object:
        del run_id
        return _preserved(
            root,
            qualification_digest if root == qualification_preservation else record_digest,
            evidence_kind=kind,
        )

    monkeypatch.setattr(
        "src.ambit.lammps_controller_evidence_binding."
        "verify_production_evidence_preservation",
        fake_preservation,
    )
    monkeypatch.setattr(
        "src.ambit.lammps_controller_evidence_binding."
        "verify_lammps_agent_controller_package",
        lambda root: object(),
    )
    destination = tmp_path / "binding"
    created = materialize_lammps_controller_evidence_binding(
        role="agent-nominal",
        qualification_root=qualification_root,
        qualification_preservation_root=qualification_preservation,
        controller_records=(
            LammpsControllerRecordBindingSource(
                record_root,
                record_preservation,
            ),
        ),
        destination=destination,
    )
    replayed = verify_lammps_controller_evidence_binding(destination)

    assert created == replayed
    assert replayed.receipt["role"] == "agent-nominal"
    assert replayed.receipt["verification"] == "pass"


def test_binding_rejects_preservation_for_different_source(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, evidence = _complete_evidence()
    wrapped = json.loads(evidence["agent-nominal"])
    qualification = json.loads(
        base64.b64decode(wrapped["qualification_payload_base64"])
    )
    qualification_root = tmp_path / "qualification"
    qualification_root.mkdir()
    (qualification_root / "qualification.json").write_text(
        json.dumps(qualification),
        encoding="utf-8",
    )
    _manifest(qualification_root)
    preservation = tmp_path / "preservation"
    preservation.mkdir()
    monkeypatch.setattr(
        "src.ambit.lammps_controller_evidence_binding."
        "verify_production_evidence_preservation",
        lambda root, kind, run_id: _preserved(
            root,
            "0" * 64,
            evidence_kind=kind,
        ),
    )

    with pytest.raises(
        LammpsControllerEvidenceBindingError,
        match="preservation",
    ):
        materialize_lammps_controller_evidence_binding(
            role="agent-nominal",
            qualification_root=qualification_root,
            qualification_preservation_root=preservation,
            controller_records=(
                LammpsControllerRecordBindingSource(
                    tmp_path / "unused-controller",
                    tmp_path / "unused-preservation",
                ),
            ),
            destination=tmp_path / "binding",
        )
