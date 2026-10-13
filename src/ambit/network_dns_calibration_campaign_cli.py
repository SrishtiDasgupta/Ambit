"""CLI for read-only verification of sealed DNS calibration evidence."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_dns_calibration_campaign import (
    NetworkDnsCalibrationCampaignError,
    verify_network_dns_calibration_campaign_v01,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-verify-network-dns-calibration-v01")
    value.add_argument("campaign_root", type=Path)
    value.add_argument("--run-id", required=True)
    value.add_argument("--node", required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        result = verify_network_dns_calibration_campaign_v01(
            arguments.campaign_root,
            expected_run_id=arguments.run_id,
            expected_node=arguments.node,
        )
    except (NetworkDnsCalibrationCampaignError, OSError, TypeError, ValueError) as exc:
        parser().exit(1, f"ambit-verify-network-dns-calibration-v01: {exc}\n")
    for profile, count in zip(result.profiles, result.event_counts):
        print(f"{profile}-r1\tpass\tevents={count}\tfailures=none")
    print("campaign-verification=pass")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
