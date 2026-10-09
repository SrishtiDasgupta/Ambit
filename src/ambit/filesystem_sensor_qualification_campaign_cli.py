"""CLI for independently sealing a filesystem qualification campaign outcome."""

from __future__ import annotations

import argparse
from pathlib import Path

from .filesystem_sensor_qualification_campaign import (
    FilesystemQualificationCampaignError,
    materialize_filesystem_qualification_campaign_outcome,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        prog="ambit-filesystem-qualification-campaign-v01"
    )
    value.add_argument("campaign_root", type=Path)
    value.add_argument("--campaign-id", required=True)
    value.add_argument("--node-name", required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        outcome = materialize_filesystem_qualification_campaign_outcome(
            campaign_root=arguments.campaign_root,
            campaign_id=arguments.campaign_id,
            node_name=arguments.node_name,
            destination=arguments.campaign_root / "campaign-outcome.json",
        )
    except (FilesystemQualificationCampaignError, ValueError, OSError) as exc:
        parser().exit(1, f"ambit-filesystem-qualification-campaign-v01: {exc}\n")
    print(
        f"campaign={outcome.campaign_id} disposition={outcome.disposition.value} "
        f"cells={len(outcome.result_bindings)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
