"""CLI for one production network lifecycle failure qualification cell."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_lifecycle_qualification import NetworkChannelLifecycleScenario
from .network_channel_lifecycle_qualification_linux import (
    NetworkChannelLifecycleQualificationLinuxConfiguration,
    NetworkChannelLifecycleQualificationLinuxError,
    execute_network_channel_lifecycle_failure,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-qualify-network-lifecycle-v01")
    parser.add_argument("run_id")
    parser.add_argument("scenario", choices=[item.value for item in NetworkChannelLifecycleScenario])
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--lifecycle-fault-collector", required=True, type=Path)
    parser.add_argument("--lifecycle-bpf", required=True, type=Path)
    parser.add_argument("--connect-collector", required=True, type=Path)
    parser.add_argument("--connect-bpf", required=True, type=Path)
    parser.add_argument("--dns-collector", required=True, type=Path)
    parser.add_argument("--dns-bpf", required=True, type=Path)
    parser.add_argument("--subject-executable", required=True, type=Path)
    parser.add_argument("--runtime-identity", required=True, type=Path)
    parser.add_argument("--build-provenance", required=True, type=Path)
    parser.add_argument("--runtime-source-manifest", required=True, type=Path)
    parser.add_argument("--readiness-timeout-seconds", type=int, default=10)
    parser.add_argument("--stop-timeout-seconds", type=int, default=2)
    arguments = parser.parse_args(argv)
    try:
        result = execute_network_channel_lifecycle_failure(
            NetworkChannelLifecycleQualificationLinuxConfiguration(
                run_id=arguments.run_id,
                output_directory=arguments.output_directory,
                scenario=NetworkChannelLifecycleScenario(arguments.scenario),
                cluster_name=arguments.cluster_name,
                cgroup_parent=arguments.cgroup_parent,
                cgroup_probe=arguments.cgroup_probe,
                lifecycle_fault_collector=arguments.lifecycle_fault_collector,
                lifecycle_bpf=arguments.lifecycle_bpf,
                connect_collector=arguments.connect_collector,
                connect_bpf=arguments.connect_bpf,
                dns_collector=arguments.dns_collector,
                dns_bpf=arguments.dns_bpf,
                subject_executable=arguments.subject_executable,
                runtime_identity=arguments.runtime_identity,
                build_provenance=arguments.build_provenance,
                runtime_source_manifest=arguments.runtime_source_manifest,
                readiness_timeout_seconds=arguments.readiness_timeout_seconds,
                stop_timeout_seconds=arguments.stop_timeout_seconds,
            )
        )
    except (
        NetworkChannelLifecycleQualificationLinuxError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-qualify-network-lifecycle-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"run_id={result.run_id}")
    print(f"scenario={result.scenario.value}")
    print("qualification=pass")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
