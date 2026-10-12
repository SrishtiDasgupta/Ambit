"""Run one deterministic v0.2 network connect qualification cell."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_connect_qualification_linux_v02 import (
    NetworkConnectQualificationLinuxV02Configuration,
    NetworkConnectQualificationLinuxV02Error,
    execute_network_connect_qualification_v02_cell,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-network-connect-qualify-v02")
    value.add_argument("profile", type=NetworkQualificationProfile, choices=tuple(NetworkQualificationProfile))
    value.add_argument("output_directory", type=Path)
    value.add_argument("--collector", required=True, type=Path)
    value.add_argument("--bpf-object", required=True, type=Path)
    value.add_argument("--workload", required=True, type=Path)
    value.add_argument("--cgroup-probe", required=True, type=Path)
    value.add_argument("--denial-policy-loader", required=True, type=Path)
    value.add_argument("--denial-policy-bpf-object", required=True, type=Path)
    value.add_argument("--cgroup-parent", required=True, type=Path)
    value.add_argument("--cluster-name", required=True)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        stream = execute_network_connect_qualification_v02_cell(
            NetworkConnectQualificationLinuxV02Configuration(
                collector=arguments.collector, bpf_object=arguments.bpf_object,
                workload=arguments.workload, cgroup_probe=arguments.cgroup_probe,
                denial_policy_loader=arguments.denial_policy_loader,
                denial_policy_bpf_object=arguments.denial_policy_bpf_object,
                cgroup_parent=arguments.cgroup_parent, output_directory=arguments.output_directory,
                cluster_name=arguments.cluster_name, profile=arguments.profile,
            )
        )
    except (NetworkConnectQualificationLinuxV02Error, OSError, ValueError) as exc:
        parser().exit(1, f"ambit-network-connect-qualify-v02: {exc}\n")
    print(f"evidence={stream.parent}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
