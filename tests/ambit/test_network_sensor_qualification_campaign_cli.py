from __future__ import annotations

from src.ambit.network_sensor_qualification_campaign_cli import parser


def test_campaign_cli_freezes_the_complete_boundary() -> None:
    arguments = parser().parse_args(
        [
            "/private/evidence/network-campaign",
            "--campaign-id",
            "network-qualification-001",
            "--node-name",
            "white-lion-node3",
        ]
    )

    assert str(arguments.campaign_root) == "/private/evidence/network-campaign"
    assert arguments.campaign_id == "network-qualification-001"
    assert arguments.node_name == "white-lion-node3"
