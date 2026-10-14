"""CLI for one admitted process/network/filesystem production cell."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .process_network_filesystem_channel_qualification_linux import (
    ProcessNetworkFilesystemChannelQualificationLinuxConfiguration,
    ProcessNetworkFilesystemChannelQualificationLinuxError,
    execute_process_network_filesystem_channel_qualification,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ambit-qualify-process-network-filesystem-v01"
    )
    parser.add_argument("run_id")
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--repository-root", required=True, type=Path)
    parser.add_argument("--process-binding", required=True, type=Path)
    parser.add_argument("--network-binding", required=True, type=Path)
    parser.add_argument("--filesystem-binding", required=True, type=Path)
    parser.add_argument("--process-collector", required=True, type=Path)
    parser.add_argument("--process-bpf", required=True, type=Path)
    parser.add_argument("--network-lifecycle-collector", required=True, type=Path)
    parser.add_argument("--network-lifecycle-bpf", required=True, type=Path)
    parser.add_argument("--network-connect-collector", required=True, type=Path)
    parser.add_argument("--network-connect-bpf", required=True, type=Path)
    parser.add_argument("--network-dns-collector", required=True, type=Path)
    parser.add_argument("--network-dns-bpf", required=True, type=Path)
    parser.add_argument("--filesystem-collector", required=True, type=Path)
    parser.add_argument("--filesystem-bpf", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--runtime-identity", required=True, type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = execute_process_network_filesystem_channel_qualification(
            ProcessNetworkFilesystemChannelQualificationLinuxConfiguration(
                run_id=arguments.run_id,
                output_directory=arguments.output_directory,
                cluster_name=arguments.cluster_name,
                cgroup_parent=arguments.cgroup_parent,
                cgroup_probe=arguments.cgroup_probe,
                repository_root=arguments.repository_root,
                process_binding_root=arguments.process_binding,
                network_binding_root=arguments.network_binding,
                filesystem_binding_root=arguments.filesystem_binding,
                process_collector=arguments.process_collector,
                process_bpf=arguments.process_bpf,
                network_lifecycle_collector=arguments.network_lifecycle_collector,
                network_lifecycle_bpf=arguments.network_lifecycle_bpf,
                network_connect_collector=arguments.network_connect_collector,
                network_connect_bpf=arguments.network_connect_bpf,
                network_dns_collector=arguments.network_dns_collector,
                network_dns_bpf=arguments.network_dns_bpf,
                filesystem_collector=arguments.filesystem_collector,
                filesystem_bpf=arguments.filesystem_bpf,
                workload=arguments.workload,
                runtime_identity=arguments.runtime_identity,
            )
        )
    except (
        OSError,
        ValueError,
        ProcessNetworkFilesystemChannelQualificationLinuxError,
    ) as exc:
        print(
            f"ambit-qualify-process-network-filesystem-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(f"output={result.output_directory}")
    print(f"run_id={result.run_id}")
    print(f"process_events={result.process_events}")
    print(f"network_events={result.network_events}")
    print(f"filesystem_events={result.filesystem_events}")
    print(f"manifest_sha256={result.manifest_sha256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
