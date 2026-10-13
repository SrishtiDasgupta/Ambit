"""CLI for deterministic Apptainer network-namespace qualification."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_bind_qualification_linux_v03 import (
    NetworkSocketQualificationLinuxV03Configuration,
    execute_network_socket_qualification_v03_cell,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output_directory", type=Path)
    parser.add_argument("--collector", required=True, type=Path)
    parser.add_argument("--bpf-object", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--apptainer", required=True, type=Path)
    parser.add_argument("--sif", required=True, type=Path)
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
            profile=NetworkQualificationProfile.APPTAINER_NETWORK_NAMESPACE,
            container_runtime=arguments.apptainer,
            container_image=arguments.sif,
        )
    )
    print(f"output={result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
