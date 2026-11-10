"""CLI for merging pinned streams without claiming upstream qualification."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .authority_observation_stream_federation import (
    AuthorityStreamFederationError,
    AuthorityStreamSource,
    federate_authority_streams,
    verify_authority_stream_federation,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("output", type=Path)
        command.add_argument("--run-id", required=True)
        command.add_argument("--source", nargs=3, action="append", required=True,
                             metavar=("LABEL", "PATH", "SHA256"))
        if name == "verify":
            command.add_argument("--output-sha256", required=True)
    args = parser.parse_args(argv)
    sources = tuple(AuthorityStreamSource(label, Path(path), digest)
                    for label, path, digest in args.source)
    try:
        if args.command == "create":
            report = federate_authority_streams(sources=sources, run_id=args.run_id,
                                               output=args.output)
        else:
            report = verify_authority_stream_federation(
                sources=sources, run_id=args.run_id, output=args.output,
                output_sha256=args.output_sha256,
            )
    except (AuthorityStreamFederationError, OSError, sqlite3.Error) as exc:
        print(f"ambit-authority-stream-federation: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
