"""CLI for trusted restoration of the accepted Phase-B process evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .process_channel_evidence_import import (
    ProcessChannelEvidenceImportError,
    restore_process_channel_evidence,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ambit-import-process-channel-evidence-v01",
        description="restore the accepted Phase-B preservation without overwriting evidence",
    )
    parser.add_argument("preservation_root", type=Path)
    parser.add_argument("destination", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    try:
        result = restore_process_channel_evidence(
            preservation_root=arguments.preservation_root,
            destination=arguments.destination,
        )
    except (OSError, ValueError, ProcessChannelEvidenceImportError) as exc:
        print(f"ambit-import-process-channel-evidence-v01: {exc}", file=sys.stderr)
        return 65
    print(
        json.dumps(
            {
                "destination": str(result.destination),
                "campaign_root": str(result.campaign_root),
                "analysis": str(result.analysis_path),
                "verification": "pass",
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
