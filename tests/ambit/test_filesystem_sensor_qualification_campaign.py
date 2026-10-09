from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.filesystem_sensor_qualification_campaign import (
    FilesystemQualificationCampaignError,
    materialize_filesystem_qualification_campaign_outcome,
    verify_filesystem_qualification_campaign,
)
from src.ambit.schemas.filesystem_sensor_qualification import (
    FilesystemQualificationDisposition,
    FilesystemQualificationResult,
    build_filesystem_qualification_matrix,
)
from src.ambit.storage.json_filesystem_sensor_qualification import (
    read_filesystem_qualification_campaign_outcome,
    write_filesystem_qualification_cell,
    write_filesystem_qualification_result,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _campaign(root: Path) -> None:
    for cell in build_filesystem_qualification_matrix():
        directory = root / cell.cell_id
        directory.mkdir()
        write_filesystem_qualification_cell(directory / "cell.json", cell)
        write_filesystem_qualification_result(
            directory / "qualification-result.json",
            FilesystemQualificationResult(
                cell_id=cell.cell_id,
                profile=cell.profile,
                disposition=FilesystemQualificationDisposition.PASS,
                observed_events=0,
                observed_tgids=0,
                observed_tids=0,
                terminal_status="stopped",
                failures=(),
            ),
        )
        (directory / "SHA256SUMS").write_text(
            "".join(
                f"{_sha256(path)}  {path.name}\n"
                for path in sorted(directory.iterdir())
            ),
            encoding="ascii",
        )


def test_complete_checksum_bound_campaign_materializes_one_canonical_outcome(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    root.mkdir()
    _campaign(root)

    outcome = materialize_filesystem_qualification_campaign_outcome(
        campaign_root=root,
        campaign_id="filesystem-qualification-001",
        node_name="white-lion-node3",
        destination=root / "campaign-outcome.json",
    )

    assert outcome.disposition is FilesystemQualificationDisposition.PASS
    assert len(outcome.result_bindings) == 29
    assert read_filesystem_qualification_campaign_outcome(
        root / "campaign-outcome.json"
    ) == outcome

    assert verify_filesystem_qualification_campaign(
        campaign_root=root,
        campaign_id="filesystem-qualification-001",
        node_name="white-lion-node3",
    ) == outcome


def test_campaign_refuses_changed_or_unexpected_evidence(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    root.mkdir()
    _campaign(root)
    first = root / build_filesystem_qualification_matrix()[0].cell_id
    (first / "qualification-result.json").write_bytes(b"changed\n")

    with pytest.raises(FilesystemQualificationCampaignError, match="checksum"):
        materialize_filesystem_qualification_campaign_outcome(
            campaign_root=root,
            campaign_id="filesystem-qualification-001",
            node_name="white-lion-node3",
            destination=root / "campaign-outcome.json",
        )

    (first / "qualification-result.json").unlink()
    (first / "unexpected").write_bytes(b"x")
    with pytest.raises(FilesystemQualificationCampaignError, match="incomplete"):
        materialize_filesystem_qualification_campaign_outcome(
            campaign_root=root,
            campaign_id="filesystem-qualification-001",
            node_name="white-lion-node3",
            destination=root / "campaign-outcome.json",
        )
