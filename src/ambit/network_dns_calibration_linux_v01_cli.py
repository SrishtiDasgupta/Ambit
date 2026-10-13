"""CLI for one controlled DNS calibration cell."""

from __future__ import annotations

import argparse
from pathlib import Path

from .network_dns_calibration_linux_v01 import (
    NetworkDnsCalibrationLinuxConfiguration,
    execute_network_dns_calibration_cell_v01,
)
from .schemas.network_sensor_qualification import NetworkQualificationProfile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=("dns-success", "dns-no-answer", "dns-failure"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--collector", type=Path, required=True)
    parser.add_argument("--bpf-object", type=Path, required=True)
    parser.add_argument("--cgroup-probe", type=Path, required=True)
    parser.add_argument("--repository-root", type=Path, required=True)
    parser.add_argument("--cgroup-parent", type=Path, default=Path("/sys/fs/cgroup"))
    parser.add_argument("--cluster-name", required=True)
    arguments = parser.parse_args(argv)
    result = execute_network_dns_calibration_cell_v01(
        NetworkDnsCalibrationLinuxConfiguration(
            arguments.python, arguments.collector, arguments.bpf_object, arguments.cgroup_probe,
            arguments.repository_root, arguments.cgroup_parent, arguments.output,
            arguments.cluster_name, NetworkQualificationProfile(arguments.profile),
        )
    )
    print(f"output={result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
