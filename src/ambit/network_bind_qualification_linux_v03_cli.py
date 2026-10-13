"""Run one deterministic v0.3 network bind qualification cell."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_bind_qualification_linux_v03 import (
    NetworkBindQualificationLinuxV03Configuration,
    NetworkBindQualificationLinuxV03Error,
    execute_network_bind_qualification_v03_cell,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-network-bind-qualify-v03")
    value.add_argument("profile", type=NetworkQualificationProfile, choices=tuple(NetworkQualificationProfile))
    value.add_argument("output_directory", type=Path)
    value.add_argument("--collector", required=True, type=Path)
    value.add_argument("--bpf-object", required=True, type=Path)
    value.add_argument("--workload", required=True, type=Path)
    value.add_argument("--cgroup-probe", required=True, type=Path)
    value.add_argument("--cgroup-parent", required=True, type=Path)
    value.add_argument("--cluster-name", required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        result = execute_network_bind_qualification_v03_cell(
            NetworkBindQualificationLinuxV03Configuration(
                collector=arguments.collector,
                bpf_object=arguments.bpf_object,
                workload=arguments.workload,
                cgroup_probe=arguments.cgroup_probe,
                cgroup_parent=arguments.cgroup_parent,
                output_directory=arguments.output_directory,
                cluster_name=arguments.cluster_name,
                profile=arguments.profile,
            )
        )
    except (NetworkBindQualificationLinuxV03Error, OSError, ValueError) as exc:
        parser().exit(1, f"ambit-network-bind-qualify-v03: {exc}\n")
    print(f"evidence={result.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
