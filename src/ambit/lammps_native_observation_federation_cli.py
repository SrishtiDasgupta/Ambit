"""Adapt native qualification packages to workload-neutral replayed federation."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from .authority_observation_stream_federation import _lines
from .authority_observation_stream_source_replay import (
    AuthoritySourceReplayError,
    AuthoritySourceRequest,
    ReplayedAuthorityStream,
    federate_replayed_authority_sources,
    verify_replayed_authority_sources,
)
from .authority_resource_policy_package import verify_authority_resource_policy_package
from .lammps_native_execution_authority import verify_lammps_native_execution_authority


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "verify"):
        command = commands.add_parser(name)
        command.add_argument("output", type=Path)
        command.add_argument("--run-id", required=True)
        for source in ("execution", "resource-policy"):
            command.add_argument(f"--{source}", type=Path, required=True)
            command.add_argument(f"--{source}-manifest-sha256", required=True)
        command.add_argument("--scheduler-normalizer", type=Path, required=True)
        command.add_argument("--scheduler-normalizer-sha256", required=True)
        if name == "verify":
            command.add_argument("--output-sha256", required=True)
    args = parser.parse_args(argv)

    def execution(directory: Path) -> ReplayedAuthorityStream:
        report = verify_lammps_native_execution_authority(
            directory, scheduler_normalizer=args.scheduler_normalizer,
        )
        if (report["verification"] != "pass"
                or report["schema_version"] != "ambit.lammps-native-execution-authority/v0.2"):
            raise AuthoritySourceReplayError("execution adapter returned unsupported evidence")
        return ReplayedAuthorityStream(str(report["run_id"]), report["observation_count"])

    def resource_policy(directory: Path) -> ReplayedAuthorityStream:
        report = verify_authority_resource_policy_package(directory)
        if (report["verification"] != "pass"
                or report["schema_version"] != "ambit.authority-resource-policy-package/v0.1"):
            raise AuthoritySourceReplayError("resource adapter returned unsupported evidence")
        return ReplayedAuthorityStream(str(report["run_id"]), report["observation_count"])

    requests = (
        AuthoritySourceRequest("execution", "native-execution-v02", args.execution,
                               args.execution_manifest_sha256),
        AuthoritySourceRequest("resources", "resource-policy-v01", args.resource_policy,
                               args.resource_policy_manifest_sha256),
    )
    adapters = {"native-execution-v02": execution, "resource-policy-v01": resource_policy}
    try:
        # Verify the exact normalizer before either upstream replayer executes it.
        for _ in _lines(args.scheduler_normalizer, args.scheduler_normalizer_sha256):
            pass
        if args.command == "create":
            report = federate_replayed_authority_sources(
                requests=requests, adapters=adapters, run_id=args.run_id, output=args.output,
            )
        else:
            report = verify_replayed_authority_sources(
                requests=requests, adapters=adapters, run_id=args.run_id, output=args.output,
                output_sha256=args.output_sha256,
            )
    except (OSError, ValueError, TypeError, sqlite3.Error) as exc:
        print(f"ambit-native-observation-federation: {exc}", file=sys.stderr)
        return 65
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
