"""Contract tests for the deterministic process-sensor stress workload."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
SOURCE = SENSOR_DIR / "process_stress_workload_v01.c"
SCHEMA = "ambit.process-stress-workload/v0.1"


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def compile_workload(output: Path, *, true_path: str | None = None) -> None:
    selected_true = true_path or shutil.which("true")
    assert selected_true is not None
    completed = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            f'-DAMBIT_STRESS_TRUE_PATH="{selected_true}"',
            str(SOURCE),
            "-o",
            str(output),
        ]
    )
    assert completed.returncode == 0, completed.stderr


@pytest.fixture(scope="module")
def workload(tmp_path_factory: pytest.TempPathFactory) -> Path:
    output = tmp_path_factory.mktemp("process_stress_workload") / "workload"
    compile_workload(output)
    return output


def cgroup_directory(tmp_path: Path) -> tuple[Path, Path]:
    directory = tmp_path / "ambit-test.scope"
    directory.mkdir()
    processes = directory / "cgroup.procs"
    processes.write_text("", encoding="ascii")
    return directory, processes


def decode_success(completed: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    assert completed.returncode == 0, completed.stderr
    assert completed.stderr == ""
    assert completed.stdout.endswith("\n")
    assert completed.stdout.count("\n") == 1
    result = json.loads(completed.stdout)
    assert result["schema_version"] == SCHEMA
    assert result["status"] == "completed"
    assert result["finished_monotonic_ns"] >= result["started_monotonic_ns"]
    return result


def assert_common_shape(result: dict[str, Any]) -> None:
    assert set(result) == {
        "burst_size",
        "completed_operations",
        "completed_workers",
        "coordinator_pid",
        "execs_per_worker",
        "expected_exec_events",
        "expected_exit_events",
        "expected_fork_events",
        "expected_total_events",
        "finished_monotonic_ns",
        "operation_count",
        "profile",
        "schema_version",
        "started_monotonic_ns",
        "status",
        "worker_count",
    }
    assert isinstance(result["coordinator_pid"], int)
    assert result["coordinator_pid"] > 0
    assert result["expected_total_events"] == (
        result["expected_fork_events"]
        + result["expected_exec_events"]
        + result["expected_exit_events"]
    )


def test_help_documents_only_the_deterministic_workload_boundary(
    workload: Path,
) -> None:
    completed = run([str(workload), "--help"])

    assert completed.returncode == 0
    assert completed.stderr == ""
    for text in (
        "--cgroup",
        "--profile sequential|burst|exec-heavy",
        "--operations",
        "--burst-size",
        "--workers",
        "--execs-per-worker",
    ):
        assert text in completed.stdout
    for excluded in ("Slurm", "Apptainer", "agent", "ring", "drain"):
        assert excluded not in completed.stdout


def test_sequential_profile_reports_independent_expected_counts(
    workload: Path, tmp_path: Path
) -> None:
    cgroup, processes = cgroup_directory(tmp_path)
    result = decode_success(
        run(
            [
                str(workload),
                "--cgroup",
                str(cgroup),
                "--profile",
                "sequential",
                "--operations",
                "3",
            ]
        )
    )

    assert_common_shape(result)
    assert result["profile"] == "sequential"
    assert result["operation_count"] == 3
    assert result["completed_operations"] == 3
    assert result["burst_size"] is None
    assert result["worker_count"] is None
    assert result["execs_per_worker"] is None
    assert result["completed_workers"] is None
    assert result["expected_fork_events"] == 3
    assert result["expected_exec_events"] == 3
    assert result["expected_exit_events"] == 4
    assert result["expected_total_events"] == 10
    assert processes.read_text(encoding="ascii") == str(result["coordinator_pid"])


def test_burst_profile_changes_arrival_shape_without_changing_formula(
    workload: Path, tmp_path: Path
) -> None:
    cgroup, processes = cgroup_directory(tmp_path)
    result = decode_success(
        run(
            [
                str(workload),
                "--cgroup",
                str(cgroup),
                "--profile",
                "burst",
                "--operations",
                "5",
                "--burst-size",
                "3",
            ]
        )
    )

    assert_common_shape(result)
    assert result["profile"] == "burst"
    assert result["operation_count"] == 5
    assert result["completed_operations"] == 5
    assert result["burst_size"] == 3
    assert result["worker_count"] is None
    assert result["execs_per_worker"] is None
    assert result["completed_workers"] is None
    assert result["expected_fork_events"] == 5
    assert result["expected_exec_events"] == 5
    assert result["expected_exit_events"] == 6
    assert result["expected_total_events"] == 16
    assert processes.read_text(encoding="ascii") == str(result["coordinator_pid"])


def test_exec_heavy_profile_reports_worker_chain_formula(
    workload: Path, tmp_path: Path
) -> None:
    cgroup, processes = cgroup_directory(tmp_path)
    result = decode_success(
        run(
            [
                str(workload),
                "--cgroup",
                str(cgroup),
                "--profile",
                "exec-heavy",
                "--workers",
                "2",
                "--execs-per-worker",
                "3",
            ]
        )
    )

    assert_common_shape(result)
    assert result["profile"] == "exec-heavy"
    assert result["operation_count"] is None
    assert result["completed_operations"] is None
    assert result["burst_size"] is None
    assert result["worker_count"] == 2
    assert result["execs_per_worker"] == 3
    assert result["completed_workers"] == 2
    assert result["expected_fork_events"] == 2
    assert result["expected_exec_events"] == 6
    assert result["expected_exit_events"] == 3
    assert result["expected_total_events"] == 11
    assert processes.read_text(encoding="ascii") == str(result["coordinator_pid"])


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--profile", "sequential", "--operations", "1"],
        ["--cgroup", "/tmp/test", "--profile", "unknown", "--operations", "1"],
        ["--cgroup", "relative", "--profile", "sequential", "--operations", "1"],
        ["--cgroup", "/tmp/test", "--profile", "sequential", "--operations", "0"],
        ["--cgroup", "/tmp/test", "--profile", "sequential", "--operations", "3333334"],
        ["--cgroup", "/tmp/test", "--profile", "sequential", "--operations", "1", "--burst-size", "1"],
        ["--cgroup", "/tmp/test", "--profile", "burst", "--operations", "2"],
        ["--cgroup", "/tmp/test", "--profile", "burst", "--operations", "2", "--burst-size", "3"],
        ["--cgroup", "/tmp/test", "--profile", "burst", "--operations", "5000", "--burst-size", "4097"],
        ["--cgroup", "/tmp/test", "--profile", "exec-heavy", "--workers", "0", "--execs-per-worker", "1"],
        ["--cgroup", "/tmp/test", "--profile", "exec-heavy", "--workers", "4097", "--execs-per-worker", "1"],
        ["--cgroup", "/tmp/test", "--profile", "exec-heavy", "--workers", "4096", "--execs-per-worker", "3000"],
        ["--cgroup", "/tmp/test", "--profile", "exec-heavy", "--workers", "1"],
        ["--cgroup", "/tmp/test", "--profile", "exec-heavy", "--workers", "1", "--execs-per-worker", "1", "--operations", "1"],
        ["--cgroup", "/tmp/test", "--profile", "sequential", "--operations", "1", "--operations", "2"],
        ["--cgroup", "/tmp/test", "--profile", "sequential", "--operations", "not-a-number"],
        ["--unknown", "value"],
    ],
)
def test_invalid_ambiguous_or_unsafe_arguments_are_rejected(
    workload: Path, arguments: list[str]
) -> None:
    completed = run([str(workload), *arguments])

    assert completed.returncode == 2
    assert completed.stdout == ""
    assert "usage:" in completed.stderr


def test_child_exec_failure_is_machine_visible_and_unqualified(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "failing-workload"
    compile_workload(executable, true_path="/definitely/missing/ambit-true")
    cgroup, _ = cgroup_directory(tmp_path)
    completed = run(
        [
            str(executable),
            "--cgroup",
            str(cgroup),
            "--profile",
            "sequential",
            "--operations",
            "2",
        ]
    )

    assert completed.returncode == 3
    assert completed.stderr != ""
    result = json.loads(completed.stdout)
    assert_common_shape(result)
    assert result["status"] == "failed"
    assert result["completed_operations"] == 0
    assert result["expected_total_events"] == 7
