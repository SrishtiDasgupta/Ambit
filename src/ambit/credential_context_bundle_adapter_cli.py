"""Read-only verification of a qualified credential-context binding package."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .credential_context_bundle_adapter import (
    CredentialContextBundleAdapterError,
    load_qualified_credential_context_channel,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-credential-context-binding-v01"
    )
    parser.add_argument("binding_root", type=Path)
    arguments = parser.parse_args(argv)
    try:
        qualified = load_qualified_credential_context_channel(
            binding_root=arguments.binding_root
        )
    except (OSError, ValueError, CredentialContextBundleAdapterError) as exc:
        print(f"ambit-verify-credential-context-binding-v01: {exc}", file=sys.stderr)
        return 65
    plan = qualified.plan
    print(
        json.dumps(
            {
                "channel": plan.channel.value,
                "producer": {
                    "identifier": plan.producer.identifier,
                    "version": plan.producer.version,
                },
                "configuration_sha256": plan.configuration_sha256,
                "scope": {
                    "identifier": plan.scope.identifier,
                    "version": plan.scope.version,
                },
                "collection_mode": plan.collection_mode.value,
                "applicability": plan.applicability.value,
                "evidence_artifact_ids": list(plan.evidence_artifact_ids),
                "qualification_run_id": qualified.qualification_run_id,
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
