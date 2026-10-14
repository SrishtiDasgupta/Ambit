from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.process_channel_preservation import (
    ProcessChannelPreservationError,
    verify_process_channel_preservation,
    write_process_campaign_manifest,
)
from src.ambit.process_channel_preservation_cli import main as preservation_main
from src.ambit.process_sensor_boundary_analysis import (
    analyze_process_boundary_campaign,
    write_process_boundary_analysis,
)
from tests.ambit.test_process_sensor_boundary_analysis import make_campaign


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _package(tmp_path: Path, *, unsafe_link: bool = False) -> tuple[Path, str]:
    campaign = make_campaign(tmp_path)
    run_id = campaign.name
    analysis = tmp_path / "boundary-analysis.json"
    write_process_boundary_analysis(analysis, analyze_process_boundary_campaign(campaign))
    root = tmp_path / "preservation"
    root.mkdir()
    campaign_manifest = root / "campaign-SHA256SUMS"
    write_process_campaign_manifest(campaign, campaign_manifest)
    archived_analysis = root / "boundary-analysis.json"
    archived_analysis.write_bytes(analysis.read_bytes())
    archive = root / f"{run_id}.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(campaign, arcname=run_id)
        if unsafe_link:
            member = tarfile.TarInfo(f"{run_id}/unsafe")
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            stream.addfile(member)
    provenance = root / "provenance.txt"
    provenance.write_text(
        "schema=ambit.process-channel-preservation/v0.1\n"
        f"run_id={run_id}\n"
        "node=white-lion-node3\n"
        f"campaign_manifest_sha256={_sha(campaign_manifest)}\n"
        f"analysis_sha256={_sha(archived_analysis)}\n"
        f"archive_sha256={_sha(archive)}\n"
        f"python_sha256={'a' * 64}\n",
        encoding="ascii",
    )
    outer = root / "SHA256SUMS"
    covered = sorted((archive, archived_analysis, campaign_manifest, provenance))
    outer.write_text(
        "".join(f"{_sha(path)}  ./{path.name}\n" for path in covered),
        encoding="ascii",
    )
    return root, run_id


def test_process_preservation_replays_archived_campaign(tmp_path: Path) -> None:
    root, run_id = _package(tmp_path)

    result = verify_process_channel_preservation(root, run_id)

    assert result.run_id == run_id
    assert result.node_name == "white-lion-node3"
    assert result.campaign_files > 100
    assert result.runs == 180


def test_process_preservation_rejects_outer_tampering(tmp_path: Path) -> None:
    root, run_id = _package(tmp_path)
    (root / "boundary-analysis.json").write_text("{}\n", encoding="ascii")

    with pytest.raises(ProcessChannelPreservationError, match="checksum"):
        verify_process_channel_preservation(root, run_id)


def test_process_preservation_rejects_unsafe_archive_member(tmp_path: Path) -> None:
    root, run_id = _package(tmp_path, unsafe_link=True)
    archive = root / f"{run_id}.tar.gz"
    provenance = root / "provenance.txt"
    values = dict(
        line.split("=", 1) for line in provenance.read_text(encoding="ascii").splitlines()
    )
    values["archive_sha256"] = _sha(archive)
    provenance.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="ascii",
    )
    covered = sorted(
        path for path in root.iterdir() if path.name != "SHA256SUMS"
    )
    (root / "SHA256SUMS").write_text(
        "".join(f"{_sha(path)}  ./{path.name}\n" for path in covered),
        encoding="ascii",
    )

    with pytest.raises(ProcessChannelPreservationError, match="unsafe|unsupported"):
        verify_process_channel_preservation(root, run_id)


def test_process_preservation_rejects_semantically_false_analysis(tmp_path: Path) -> None:
    root, run_id = _package(tmp_path)
    analysis = root / "boundary-analysis.json"
    value = json.loads(analysis.read_bytes())
    value["selected_setting"] = None
    analysis.write_text(
        json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    provenance = root / "provenance.txt"
    values = dict(
        line.split("=", 1) for line in provenance.read_text(encoding="ascii").splitlines()
    )
    values["analysis_sha256"] = _sha(analysis)
    provenance.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="ascii",
    )
    covered = sorted(
        path for path in root.iterdir() if path.name != "SHA256SUMS"
    )
    (root / "SHA256SUMS").write_text(
        "".join(f"{_sha(path)}  ./{path.name}\n" for path in covered),
        encoding="ascii",
    )

    with pytest.raises(ProcessChannelPreservationError, match="analysis"):
        verify_process_channel_preservation(root, run_id)


def test_process_preservation_rejects_noncanonical_analysis(tmp_path: Path) -> None:
    root, run_id = _package(tmp_path)
    analysis = root / "boundary-analysis.json"
    analysis.write_bytes(analysis.read_bytes().replace(b'"runs":[', b'"runs": [', 1))
    provenance = root / "provenance.txt"
    values = dict(
        line.split("=", 1) for line in provenance.read_text(encoding="ascii").splitlines()
    )
    values["analysis_sha256"] = _sha(analysis)
    provenance.write_text(
        "".join(f"{key}={value}\n" for key, value in values.items()),
        encoding="ascii",
    )
    covered = sorted(
        path for path in root.iterdir() if path.name != "SHA256SUMS"
    )
    (root / "SHA256SUMS").write_text(
        "".join(f"{_sha(path)}  ./{path.name}\n" for path in covered),
        encoding="ascii",
    )

    with pytest.raises(ProcessChannelPreservationError, match="canonical"):
        verify_process_channel_preservation(root, run_id)


def test_process_preservation_cli_writes_manifest_and_verifies(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    campaign = make_campaign(tmp_path / "manifest-case")
    (campaign / "empty-diagnostic.log").write_bytes(b"")
    manifest = tmp_path / "campaign-SHA256SUMS"
    assert preservation_main(["manifest", str(campaign), str(manifest)]) == 0
    assert manifest.is_file()
    assert "files=" in capsys.readouterr().out

    root, run_id = _package(tmp_path / "verify-case")
    assert preservation_main(["verify", str(root), run_id]) == 0
    output = capsys.readouterr().out
    assert "verification=pass" in output
    assert "runs=180" in output
