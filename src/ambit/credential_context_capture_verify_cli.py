"""CLI for independent verification of a credential-context capture."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    verify_credential_context_capture,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-verify-credential-context-v01")
    parser.add_argument("capture", type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = verify_credential_context_capture(arguments.capture)
    except (CredentialContextCaptureRunError, OSError, ValueError) as exc:
        print(f"ambit-verify-credential-context-v01: {exc}", file=sys.stderr)
        return 65
    print(f"run_id={result.snapshot.run_id}")
    print("verification=pass")
    print(f"annotations={len(result.snapshot.annotations)}")
    print(f"disposition={result.outcome.disposition.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
