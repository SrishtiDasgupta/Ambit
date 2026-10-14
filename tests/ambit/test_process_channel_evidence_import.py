from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.process_channel_evidence_import import (
    ProcessChannelEvidenceImportError,
    ProcessChannelPreservationIdentity,
    restore_process_channel_evidence,
)


CAMPAIGN_ID = "white-lion-boundary-phase-b-test"


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_manifest(path: Path, entries: dict[str, bytes]) -> bytes:
    payload = b"".join(
        f"{_sha(value)}  {name}\n".encode("ascii")
        for name, value in sorted(entries.items())
    )
    path.write_bytes(payload)
    return payload


def _preservation(tmp_path: Path, *, unsafe_link: bool = False) -> tuple[Path, ProcessChannelPreservationIdentity]:
    root = tmp_path / "preservation"
    analysis = root / "derived-analysis"
    analysis.mkdir(parents=True)
    archive_path = root / "phase-b-campaign.tar.gz"
    campaign_files = {
        "campaign-plan.json": b'{"schema_version":"test"}\n',
        "runs/run-001/raw/provenance.json": b'{"run_id":"run-001"}\n',
    }
    with tarfile.open(archive_path, "w:gz") as archive:
        for relative, payload in campaign_files.items():
            member = tarfile.TarInfo(f"{CAMPAIGN_ID}/{relative}")
            member.size = len(payload)
            member.mode = 0o400
            archive.addfile(member, io.BytesIO(payload))
        if unsafe_link:
            member = tarfile.TarInfo(f"{CAMPAIGN_ID}/unsafe")
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            archive.addfile(member)
    source_provenance = b"schema=ambit.test-preservation/v0.1\n"
    (root / "provenance.txt").write_bytes(source_provenance)
    outer_manifest = _write_manifest(
        root / "SHA256SUMS",
        {
            archive_path.name: archive_path.read_bytes(),
            "provenance.txt": source_provenance,
        },
    )
    analysis_payload = b'{"schema_version":"ambit.process-sensor-boundary-analysis/v0.1"}\n'
    analysis_provenance = b"schema=ambit.test-analysis/v0.1\n"
    (analysis / "phase-b-analysis.json").write_bytes(analysis_payload)
    (analysis / "analysis-provenance.txt").write_bytes(analysis_provenance)
    analysis_manifest = _write_manifest(
        analysis / "ANALYSIS_SHA256SUMS",
        {
            "analysis-provenance.txt": analysis_provenance,
            "phase-b-analysis.json": analysis_payload,
        },
    )
    return root, ProcessChannelPreservationIdentity(
        campaign_id=CAMPAIGN_ID,
        archive_name=archive_path.name,
        analysis_directory="derived-analysis",
        preservation_manifest_sha256=_sha(outer_manifest),
        analysis_manifest_sha256=_sha(analysis_manifest),
        analysis_sha256=_sha(analysis_payload),
    )


def test_restore_process_channel_evidence_is_atomic_and_source_bound(tmp_path: Path) -> None:
    source, identity = _preservation(tmp_path)
    destination = tmp_path / "restored"

    result = restore_process_channel_evidence(
        preservation_root=source,
        destination=destination,
        identity=identity,
    )

    assert result.campaign_root == destination / CAMPAIGN_ID
    assert result.analysis_path == destination / "derived-analysis/phase-b-analysis.json"
    assert (result.campaign_root / "campaign-plan.json").is_file()
    assert (result.campaign_root / "runs/run-001/raw/provenance.json").is_file()
    provenance = json.loads((destination / "restoration-provenance.json").read_text())
    assert provenance["campaign_id"] == CAMPAIGN_ID
    assert provenance["preservation_manifest_sha256"] == identity.preservation_manifest_sha256
    assert provenance["analysis_sha256"] == identity.analysis_sha256
    manifest = (destination / "SHA256SUMS").read_text(encoding="ascii")
    assert "restoration-provenance.json" in manifest
    assert f"{CAMPAIGN_ID}/campaign-plan.json" in manifest


def test_restore_rejects_changed_preservation_manifest(tmp_path: Path) -> None:
    source, identity = _preservation(tmp_path)
    (source / "SHA256SUMS").write_bytes(b"0" * 64 + b"  phase-b-campaign.tar.gz\n")

    with pytest.raises(ProcessChannelEvidenceImportError, match="trusted digest"):
        restore_process_channel_evidence(
            preservation_root=source,
            destination=tmp_path / "restored",
            identity=identity,
        )


def test_restore_rejects_archive_links(tmp_path: Path) -> None:
    source, identity = _preservation(tmp_path, unsafe_link=True)

    with pytest.raises(ProcessChannelEvidenceImportError, match="unsafe archive member"):
        restore_process_channel_evidence(
            preservation_root=source,
            destination=tmp_path / "restored",
            identity=identity,
        )


def test_restore_refuses_existing_destination(tmp_path: Path) -> None:
    source, identity = _preservation(tmp_path)
    destination = tmp_path / "restored"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        restore_process_channel_evidence(
            preservation_root=source,
            destination=destination,
            identity=identity,
        )
