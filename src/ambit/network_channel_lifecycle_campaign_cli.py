"""CLI for independent verification of a production-network lifecycle campaign."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_lifecycle_campaign import (
    NetworkChannelLifecycleCampaignError,
    verify_network_channel_lifecycle_campaign,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-network-lifecycle-campaign-v01")
    parser.add_argument("root", type=Path)
    parser.add_argument("run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_network_channel_lifecycle_campaign(arguments.root, arguments.run_id)
    except (NetworkChannelLifecycleCampaignError, OSError, ValueError) as exc:
        print(f"ambit-verify-network-lifecycle-campaign-v01: {exc}", file=sys.stderr)
        return 65
    print(f"campaign={result.run_id}")
    print(f"node={result.node_name}")
    print(f"scenarios={len(result.scenarios)}")
    print("verification=pass")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
