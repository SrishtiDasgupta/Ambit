"""CLI for one deliberate network loss or interruption qualification cell."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    execute_network_bind_qualification_v03_cell,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=("loss-sentinel", "interrupted-inflight"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--collector", required=True, type=Path)
    parser.add_argument("--bpf-object", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--cgroup-parent", required=True, type=Path)
    parser.add_argument("--cluster-name", required=True)
    arguments = parser.parse_args()
    execute_network_bind_qualification_v03_cell(
        NetworkBindQualificationLinuxV03Configuration(
            collector=arguments.collector,
            bpf_object=arguments.bpf_object,
            workload=arguments.workload,
            cgroup_probe=arguments.cgroup_probe,
            cgroup_parent=arguments.cgroup_parent,
            output_directory=arguments.output,
            cluster_name=arguments.cluster_name,
            profile=NetworkQualificationProfile(arguments.profile),
            readiness_timeout_seconds=60,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
