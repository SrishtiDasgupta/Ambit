"""Independently validate one DNS packet-hook capability result."""

from __future__ import annotations

import sys
from pathlib import Path

from .network_dns_capability_probe import (
    NetworkDnsCapabilityProbeError,
    decode_network_dns_capability_result,
)


def main(argv: list[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if len(arguments) != 1:
        print(
            "usage: python -m src.ambit.network_dns_capability_probe_cli "
            "ABSOLUTE_RESULT",
            file=sys.stderr,
        )
        return 64
    path = Path(arguments[0])
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        print("DNS capability result path is unsafe", file=sys.stderr)
        return 66
    try:
        result = decode_network_dns_capability_result(path.read_bytes())
    except (OSError, NetworkDnsCapabilityProbeError) as exc:
        print(f"DNS capability result rejected: {exc}", file=sys.stderr)
        return 65
    for item in result.candidates:
        stages = (
            ("open", item.open_status),
            ("program", item.program_status),
            ("load", item.load_status),
            ("attach", item.attach_status),
        )
        failure = next(
            (f"{name}_status={status}" for name, status in stages if status != 0),
            "all_status=0",
        )
        support = "supported" if item.supported else "unsupported"
        print(f"{item.capability}\t{support}\t{failure}")
    print(f"probe_scope={result.probe_scope}")
    print(f"dns_semantic_source={result.dns_semantic_source}")
    supported = sum(item.supported for item in result.candidates)
    print(f"validation=pass\tsupported={supported}/{len(result.candidates)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
