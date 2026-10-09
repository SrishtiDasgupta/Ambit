"""Command-line entry point for one privileged filesystem qualification cell."""

from __future__ import annotations

import argparse
from pathlib import Path

from .filesystem_sensor_qualification_linux import (
    FilesystemLinuxQualificationConfiguration,
    FilesystemLinuxQualificationError,
    execute_filesystem_qualification_cell,
)
from .storage.json_filesystem_sensor_qualification import (
    read_filesystem_qualification_cell,
)


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(prog="ambit-filesystem-qualify-v01")
    value.add_argument("cell", type=Path)
    value.add_argument("output_parent", type=Path)
    value.add_argument("--collector", required=True, type=Path)
    value.add_argument("--bpf-object", required=True, type=Path)
    value.add_argument("--workload", required=True, type=Path)
    value.add_argument("--cgroup-probe", required=True, type=Path)
    value.add_argument("--bpftool", required=True, type=Path)
    value.add_argument("--cgroup-parent", required=True, type=Path)
    value.add_argument("--workspace-parent", required=True, type=Path)
    value.add_argument("--cluster-name", required=True)
    value.add_argument("--workload-uid", required=True, type=int)
    value.add_argument("--workload-gid", required=True, type=int)
    return value


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        cell = read_filesystem_qualification_cell(arguments.cell)
        final = execute_filesystem_qualification_cell(
            cell=cell,
            configuration=FilesystemLinuxQualificationConfiguration(
                collector=arguments.collector,
                bpf_object=arguments.bpf_object,
                workload=arguments.workload,
                cgroup_probe=arguments.cgroup_probe,
                bpftool=arguments.bpftool,
                cgroup_parent=arguments.cgroup_parent,
                output_parent=arguments.output_parent,
                workspace_parent=arguments.workspace_parent,
                cluster_name=arguments.cluster_name,
                workload_uid=arguments.workload_uid,
                workload_gid=arguments.workload_gid,
            ),
        )
    except (FilesystemLinuxQualificationError, ValueError, OSError) as exc:
        parser().exit(1, f"ambit-filesystem-qualify-v01: {exc}\n")
    print(f"evidence={final}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
