"""Independently validate and summarize one raw network capability result."""

from __future__ import annotations

import sys
from pathlib import Path

from .network_capability_probe import (
    NetworkCapabilityProbeValidationError,
    decode_network_capability_probe_result,
)


def _failure_stage(candidate: object) -> tuple[str, int]:
    for field in ("open_status", "program_status", "load_status", "attach_status"):
        status = getattr(candidate, field)
        if status != 0:
            return field, status
    raise AssertionError("unsupported candidate has no failed stage")


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1:
        print(
            "usage: python -m src.ambit.network_capability_probe_cli "
            "ABSOLUTE_RESULT_JSON",
            file=sys.stderr,
        )
        return 64
    path = Path(arguments[0])
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        print(
            "network capability result must be an absolute regular non-symlink file",
            file=sys.stderr,
        )
        return 66
    try:
        result = decode_network_capability_probe_result(path.read_bytes())
    except (OSError, NetworkCapabilityProbeValidationError) as exc:
        print(f"network capability result rejected: {exc}", file=sys.stderr)
        return 65
    supported_count = 0
    for candidate in result.candidates:
        if candidate.supported:
            supported_count += 1
            print(f"{candidate.capability}\tsupported\tall_status=0")
        else:
            stage, status = _failure_stage(candidate)
            print(f"{candidate.capability}\tunsupported\t{stage}={status}")
    print(f"probe_scope={result.probe_scope}")
    print(f"dns_semantic_source={result.dns_semantic_source}")
    print(f"validation=pass\tsupported={supported_count}/{len(result.candidates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
