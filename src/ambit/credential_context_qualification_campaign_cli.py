"""CLI for independent credential-context qualification replay."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .credential_context_qualification_campaign import (
    CredentialContextQualificationCampaignError,
    verify_credential_context_qualification_campaign,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-verify-credential-context-qualification-v01"
    )
    parser.add_argument("campaign", type=Path)
    parser.add_argument("run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_credential_context_qualification_campaign(
            arguments.campaign, arguments.run_id
        )
    except (CredentialContextQualificationCampaignError, OSError, ValueError) as exc:
        print(
            f"ambit-verify-credential-context-qualification-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(f"run_id={result.run_id}")
    print(f"node={result.node_name}")
    print("verification=pass")
    print(f"present_annotations={result.present_annotations}")
    print(f"empty_annotations={result.empty_annotations}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
