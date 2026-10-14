"""Read-only CLI verification of a qualified production network binding."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .network_channel_bundle_adapter import (
    NetworkChannelBundleAdapterError,
    load_qualified_network_channel,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-network-channel-binding-v01",
        description=(
            "independently verify a source-bound production network package and "
            "derive its common sensor-channel plan"
        ),
    )
    parser.add_argument("binding_root", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = load_qualified_network_channel(binding_root=arguments.binding_root)
    except NetworkChannelBundleAdapterError as exc:
        print(f"ambit-verify-network-channel-binding-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "applicability": result.plan.applicability.value,
                "channel": result.plan.channel.value,
                "collection_mode": result.plan.collection_mode.value,
                "configuration_sha256": result.plan.configuration_sha256,
                "evidence_artifact_ids": list(result.plan.evidence_artifact_ids),
                "producer": {
                    "identifier": result.plan.producer.identifier,
                    "version": result.plan.producer.version,
                },
                "qualification_run_id": result.qualification_run_id,
                "scope": {
                    "identifier": result.plan.scope.identifier,
                    "version": result.plan.scope.version,
                },
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
