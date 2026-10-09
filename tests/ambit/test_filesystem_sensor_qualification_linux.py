from __future__ import annotations

import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.filesystem_sensor_qualification_linux import (
    FilesystemLinuxQualificationConfiguration,
    FilesystemLinuxQualificationError,
    _collector_command,
    _require_frozen_cell,
    _workload_command,
)
from src.ambit.filesystem_sensor_qualification_linux_cli import parser
from src.ambit.filesystem_sensor_qualification_plan_cli import main as plan_main
from src.ambit.schemas.filesystem_sensor_qualification import (
    build_filesystem_qualification_matrix,
)
from src.ambit.storage.json_filesystem_sensor_qualification import (
    read_filesystem_qualification_cell,
)


def configuration(tmp_path: Path) -> FilesystemLinuxQualificationConfiguration:
    files = {}
    for name in ("collector", "bpf", "workload", "cgroup-probe", "bpftool"):
        path = tmp_path / name
        path.write_bytes(name.encode())
        files[name] = path
    for name in ("cgroup", "output", "workspace"):
        (tmp_path / name).mkdir()
    return FilesystemLinuxQualificationConfiguration(
        collector=files["collector"],
        bpf_object=files["bpf"],
        workload=files["workload"],
        cgroup_probe=files["cgroup-probe"],
        bpftool=files["bpftool"],
        cgroup_parent=tmp_path / "cgroup",
        output_parent=tmp_path / "output",
        workspace_parent=tmp_path / "workspace",
        cluster_name="white-lion",
        workload_uid=39200065,
        workload_gid=39200065,
    )


def test_commands_bind_the_complete_cell_scope_and_workload_boundary(
    tmp_path: Path,
) -> None:
    config = configuration(tmp_path)
    cell = build_filesystem_qualification_matrix()[0]
    collector = _collector_command(
        config,
        cell,
        Path("/sys/fs/cgroup/target"),
        42,
        Path("/evidence/raw"),
        Path("/evidence/terminal"),
        9,
    )
    workload = _workload_command(
        config,
        cell,
        Path("/workspace/input"),
        Path("/sys/fs/cgroup/target"),
        0,
        10,
        Path("/evidence/workload.partial"),
    )

    assert collector[1:] == (
        str(config.bpf_object),
        "/sys/fs/cgroup/target",
        "42",
        "exact",
        "262144",
        "1000",
        "/evidence/raw",
        "/evidence/terminal",
        "9",
    )
    assert workload[1:] == (
        "existing-success",
        "/workspace/input",
        "/sys/fs/cgroup/target",
        "1",
        "0",
        "39200065",
        "39200065",
        "10",
        "/evidence/workload.partial",
    )


def test_configuration_rejects_relative_or_symlinked_trusted_inputs(
    tmp_path: Path,
) -> None:
    config = configuration(tmp_path)
    with pytest.raises(FilesystemLinuxQualificationError, match="absolute"):
        FilesystemLinuxQualificationConfiguration(
            **{**config.__dict__, "collector": Path("relative")}
        )

    link = tmp_path / "collector-link"
    os.symlink(config.collector, link)
    with pytest.raises(FilesystemLinuxQualificationError, match="non-symlink"):
        FilesystemLinuxQualificationConfiguration(
            **{**config.__dict__, "collector": link}
        )


def test_plan_cli_writes_all_private_canonical_cells(tmp_path: Path) -> None:
    destination = tmp_path / "matrix"

    assert plan_main((str(destination),)) == 0
    files = tuple(sorted(destination.glob("*.json")))
    assert len(files) == 29
    assert all(path.stat().st_mode & 0o777 == 0o600 for path in files)
    assert {
        read_filesystem_qualification_cell(path).cell_id for path in files
    } == {cell.cell_id for cell in build_filesystem_qualification_matrix()}


def test_executor_cli_help_exposes_every_trusted_external_input() -> None:
    help_text = parser().format_help()
    for option in (
        "--collector",
        "--bpf-object",
        "--workload",
        "--cgroup-probe",
        "--bpftool",
        "--cgroup-parent",
        "--workspace-parent",
        "--cluster-name",
        "--workload-uid",
        "--workload-gid",
    ):
        assert option in help_text


def test_executor_rejects_a_valid_but_mutated_matrix_cell() -> None:
    cell = build_filesystem_qualification_matrix()[0]
    _require_frozen_cell(cell)

    with pytest.raises(FilesystemLinuxQualificationError, match="frozen v0.1"):
        _require_frozen_cell(replace(cell, ring_capacity_bytes=524_288))
