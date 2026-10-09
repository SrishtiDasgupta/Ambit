"""Command-line boundary for independent AMBIT evidence verification."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from .evidence_package_verifier import EvidencePackageVerificationError
from .evidence_verification_coordinator import (
    EvidenceVerificationCoordinationError,
    coordinate_evidence_verification,
)
from .schemas.evidence_verification import VerificationDisposition


def _absolute(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("path must be absolute")
    return path


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="ambit-verify-evidence-v01",
        description=(
            "independently re-hash and verify one sealed AMBIT evidence package"
        ),
    )
    result.add_argument("run_root", type=_absolute)
    result.add_argument("output", type=_absolute)
    result.add_argument("--verification-id", required=True)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        expected_output = arguments.run_root / "evidence-verification.json"
        if arguments.output != expected_output:
            raise EvidenceVerificationCoordinationError(
                f"output must be the fixed path {expected_output}"
            )
        coordinated = coordinate_evidence_verification(
            arguments.run_root,
            verification_id=arguments.verification_id,
            verified_at_utc=datetime.now(timezone.utc),
        )
        report = coordinated.report
    except (
        EvidencePackageVerificationError,
        EvidenceVerificationCoordinationError,
        OSError,
        TypeError,
        ValueError,
    ) as exc:
        print(f"ambit-verify-evidence-v01: {exc}", file=sys.stderr)
        return 64
    print(
        f"disposition={report.disposition.value} "
        f"run_id={report.run_id} "
        f"epoch={report.compatibility_epoch_id} "
        f"created={str(coordinated.created).lower()}"
    )
    return 0 if report.disposition is VerificationDisposition.VERIFIED else 2


if __name__ == "__main__":
    raise SystemExit(main())
