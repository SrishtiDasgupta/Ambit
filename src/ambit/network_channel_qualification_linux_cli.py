"""CLI for the deterministic combined production-network qualification cell."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .network_channel_qualification_linux import (
    NetworkChannelQualificationLinuxConfiguration,
    NetworkChannelQualificationLinuxError,
    execute_network_channel_qualification,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ambit-qualify-network-channel-v01")
    parser.add_argument("run_id")
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--lifecycle-collector", required=True, type=Path)
    parser.add_argument("--lifecycle-bpf", required=True, type=Path)
    parser.add_argument("--connect-collector", required=True, type=Path)
    parser.add_argument("--connect-bpf", required=True, type=Path)
    parser.add_argument("--dns-collector", required=True, type=Path)
    parser.add_argument("--dns-bpf", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--runtime-identity", required=True, type=Path)
    parser.add_argument("--build-provenance", required=True, type=Path)
    parser.add_argument("--runtime-source-manifest", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = execute_network_channel_qualification(
            NetworkChannelQualificationLinuxConfiguration(
                run_id=arguments.run_id,
                output_directory=arguments.output_directory,
                cluster_name=arguments.cluster_name,
                cgroup_parent=arguments.cgroup_parent,
                cgroup_probe=arguments.cgroup_probe,
                socket_lifecycle_transfer_collector=arguments.lifecycle_collector,
                socket_lifecycle_transfer_bpf=arguments.lifecycle_bpf,
                socket_connect_shutdown_collector=arguments.connect_collector,
                socket_connect_shutdown_bpf=arguments.connect_bpf,
                dns_collector=arguments.dns_collector,
                dns_bpf=arguments.dns_bpf,
                workload=arguments.workload,
                runtime_identity=arguments.runtime_identity,
                build_provenance=arguments.build_provenance,
                runtime_source_manifest=arguments.runtime_source_manifest,
            )
        )
    except (
        NetworkChannelQualificationLinuxError,
        FileExistsError,
        OSError,
        ValueError,
    ) as exc:
        print(f"ambit-qualify-network-channel-v01: {exc}", file=sys.stderr)
        return 65
    print(f"output={result.output_directory}")
    print(f"run_id={result.run_id}")
    print(f"events={result.event_count}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
