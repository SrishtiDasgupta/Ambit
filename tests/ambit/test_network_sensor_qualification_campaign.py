from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.network_sensor_qualification_campaign import (
    NetworkQualificationCampaignError,
    materialize_network_qualification_campaign_outcome,
    verify_network_qualification_campaign,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationDisposition,
    NetworkQualificationResult,
    build_network_qualification_matrix,
)
from src.ambit.storage.json_network_sensor_qualification import (
    read_network_qualification_campaign_outcome,
    write_network_qualification_cell,
    write_network_qualification_result,
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _campaign(root: Path) -> None:
    for cell in build_network_qualification_matrix():
        directory = root / cell.cell_id
        directory.mkdir()
        write_network_qualification_cell(directory / "cell.json", cell)
        write_network_qualification_result(
            directory / "qualification-result.json",
            NetworkQualificationResult(
                cell_id=cell.cell_id,
                profile=cell.profile,
                disposition=NetworkQualificationDisposition.PASS,
                observed_events=0,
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

    outcome = materialize_network_qualification_campaign_outcome(
        campaign_root=root,
        campaign_id="network-qualification-001",
        node_name="white-lion-node3",
        destination=root / "campaign-outcome.json",
    )

    assert outcome.disposition is NetworkQualificationDisposition.PASS
    assert len(outcome.result_bindings) == 92
    assert read_network_qualification_campaign_outcome(
        root / "campaign-outcome.json"
    ) == outcome
    assert verify_network_qualification_campaign(
        campaign_root=root,
        campaign_id="network-qualification-001",
        node_name="white-lion-node3",
    ) == outcome


def test_campaign_refuses_changed_or_unexpected_evidence(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    root.mkdir()
    _campaign(root)
    first = root / build_network_qualification_matrix()[0].cell_id
    (first / "qualification-result.json").write_bytes(b"changed\n")

    with pytest.raises(NetworkQualificationCampaignError, match="checksum"):
        materialize_network_qualification_campaign_outcome(
            campaign_root=root,
            campaign_id="network-qualification-001",
            node_name="white-lion-node3",
            destination=root / "campaign-outcome.json",
        )

    (first / "qualification-result.json").unlink()
    (first / "unexpected").write_bytes(b"x")
    with pytest.raises(NetworkQualificationCampaignError, match="incomplete"):
        materialize_network_qualification_campaign_outcome(
            campaign_root=root,
            campaign_id="network-qualification-001",
            node_name="white-lion-node3",
            destination=root / "campaign-outcome.json",
        )
