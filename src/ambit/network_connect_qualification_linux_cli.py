"""Run the one-cell Linux network connect qualification executor."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .network_connect_qualification_linux import (
    NetworkConnectQualificationLinuxConfiguration,
    NetworkConnectQualificationLinuxError,
    execute_network_connect_qualification_cell,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-network-connect-qualify-v01")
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
        stream = execute_network_connect_qualification_cell(
            NetworkConnectQualificationLinuxConfiguration(
                collector=arguments.collector,
                bpf_object=arguments.bpf_object,
                workload=arguments.workload,
                cgroup_probe=arguments.cgroup_probe,
                cgroup_parent=arguments.cgroup_parent,
                output_directory=arguments.output_directory,
                cluster_name=arguments.cluster_name,
            )
        )
    except (NetworkConnectQualificationLinuxError, OSError, ValueError) as exc:
        parser().exit(1, f"ambit-network-connect-qualify-v01: {exc}\n")
    print(f"evidence={stream.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
