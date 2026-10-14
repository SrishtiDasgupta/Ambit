"""CLI for generic production-evidence preservation verification."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .production_evidence_preservation import (
    ProductionEvidencePreservationError,
    verify_production_evidence_preservation,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-production-preservation-v01")
    parser.add_argument("root", type=Path)
    parser.add_argument("evidence_kind")
    parser.add_argument("run_id")
    arguments = parser.parse_args(argv)
    try:
        result = verify_production_evidence_preservation(
            arguments.root, arguments.evidence_kind, arguments.run_id
        )
    except (OSError, ValueError, ProductionEvidencePreservationError) as exc:
        print(f"ambit-verify-production-preservation-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.run_id}")
    print(f"kind={result.evidence_kind}")
    print(f"node={result.node_name}")
    print(f"archived_files={result.archived_files}")
    print("verification=pass")
    print(f"archive_sha256={result.archive_sha256}")
    print(f"manifest_sha256={result.preservation_manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
