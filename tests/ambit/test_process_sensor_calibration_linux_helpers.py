from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/process_lifecycle"
LAUNCHER_SOURCE = SENSOR / "calibration_launch_v01.c"
CGROUP_SOURCE = SENSOR / "calibration_cgroup_id_v01.c"


def test_linux_helper_sources_are_explicit_and_separate() -> None:
    assert LAUNCHER_SOURCE.is_file()
    assert CGROUP_SOURCE.is_file()
    launcher = LAUNCHER_SOURCE.read_text(encoding="utf-8")
    probe = CGROUP_SOURCE.read_text(encoding="utf-8")
    assert "sched_setaffinity" in launcher
    assert "sched_getaffinity" in launcher
    assert "execvp" in launcher
    assert "name_to_handle_at" in probe
    assert "execvp" not in probe


def compile_helper(source: Path, output: Path) -> None:
    compiler = shutil.which("cc")
    assert compiler is not None
    result = subprocess.run(
        [
            compiler,
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-O2",
            str(source),
            "-o",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(platform.system() != "Linux", reason="Linux affinity contract")
def test_launcher_sets_single_cpu_reports_it_then_executes(tmp_path: Path) -> None:
    executable = tmp_path / "ambit-calibration-launch-v01"
    compile_helper(LAUNCHER_SOURCE, executable)
    allowed = sorted(os.sched_getaffinity(0))
    assert allowed
    ready_read, ready_write = os.pipe()
    try:
        process = subprocess.Popen(
            [
                str(executable),
                "--cpu",
                str(allowed[0]),
                "--status-fd",
                str(ready_write),
                "--",
                "/bin/true",
            ],
            pass_fds=(ready_write,),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        os.close(ready_write)
        ready_write = -1
        token = os.read(ready_read, 256)
        stdout, stderr = process.communicate(timeout=10)
    finally:
        os.close(ready_read)
        if ready_write >= 0:
            os.close(ready_write)

    assert process.returncode == 0, stderr
    assert token == (
        f"ambit-calibration-launch-ready-v0.1 cpu={allowed[0]}\n".encode("ascii")
    )
    assert stdout == ""
    assert stderr == ""


@pytest.mark.skipif(platform.system() != "Linux", reason="Linux cgroup-v2 contract")
def test_cgroup_probe_reports_positive_kernel_identity(tmp_path: Path) -> None:
    executable = tmp_path / "ambit-calibration-cgroup-id-v01"
    compile_helper(CGROUP_SOURCE, executable)
    result = subprocess.run(
        [str(executable), "--cgroup", "/sys/fs/cgroup"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    prefix = "ambit-cgroup-id-v0.1 "
    assert result.stdout.startswith(prefix)
    assert result.stdout.endswith("\n")
    assert int(result.stdout[len(prefix) :]) > 0
    assert result.stderr == ""
