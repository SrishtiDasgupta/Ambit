"""CLI for controlled v0.3 socket-transfer qualification cells."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    execute_network_socket_qualification_v03_cell,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


_PROFILES = (
    NetworkQualificationProfile.TRANSFER_IPV4_UDP,
    NetworkQualificationProfile.TRANSFER_IPV6_UDP,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_PATHNAME,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_ABSTRACT,
    NetworkQualificationProfile.TRANSFER_UNIX_DATAGRAM_UNNAMED,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=tuple(value.value for value in _PROFILES))
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--collector", required=True, type=Path)
    parser.add_argument("--bpf-object", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cluster-name", required=True)
    arguments = parser.parse_args()
    result = execute_network_socket_qualification_v03_cell(
        NetworkSocketQualificationLinuxV03Configuration(
            collector=arguments.collector,
            bpf_object=arguments.bpf_object,
            workload=arguments.workload,
            cgroup_probe=arguments.cgroup_probe,
            cgroup_parent=arguments.cgroup_parent,
            output_directory=arguments.output_directory,
            cluster_name=arguments.cluster_name,
            profile=NetworkQualificationProfile(arguments.profile),
        )
    )
    print(f"output={result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
