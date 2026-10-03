"""Linux build and command-line contract for the process collector executable."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires the Linux libbpf collector toolchain",
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
MAIN_SOURCE = SENSOR_DIR / "collector_main_v01.c"

SOURCES = [
    MAIN_SOURCE,
    SENSOR_DIR / "readiness_v01.c",
    SENSOR_DIR / "collector_v01.c",
    SENSOR_DIR / "linux_metadata_system_provider_v01.c",
    SENSOR_DIR / "linux_metadata_system_v01.c",
    SENSOR_DIR / "linux_metadata_v01.c",
    SENSOR_DIR / "metadata_v01.c",
    SENSOR_DIR / "bpf_runtime_v01.c",
    SENSOR_DIR / "bpf_load_v01.c",
    SENSOR_DIR / "decoder_v01.c",
    SENSOR_DIR / "health_builder_v01.c",
    SENSOR_DIR / "stream_writer_v01.c",
    SENSOR_DIR / "control_jsonl_v01.c",
    SENSOR_DIR / "event_jsonl_v01.c",
    SENSOR_DIR / "json_writer_v01.c",
]


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def artifact_directory(tmp_path_factory: pytest.TempPathFactory) -> Path:
    configured = os.environ.get("AMBIT_COLLECTOR_ARTIFACT_DIR")
    directory = (
        Path(configured)
        if configured
        else tmp_path_factory.mktemp("process_collector_executable")
    )
    directory.mkdir(parents=True, exist_ok=True)
    return directory


@pytest.fixture(scope="module")
def collector_executable(tmp_path_factory: pytest.TempPathFactory) -> Path:
    artifacts = artifact_directory(tmp_path_factory)
    pkg_config = run(["pkg-config", "--cflags", "--libs", "libbpf"])
    assert pkg_config.returncode == 0, pkg_config.stderr

    executable = artifacts / "ambit-process-collector-v01"
    compiled = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            *(str(source) for source in SOURCES),
            "-o",
            str(executable),
            *shlex.split(pkg_config.stdout),
            "-lcrypto",
        ]
    )
    assert compiled.returncode == 0, compiled.stderr
    return executable


def valid_arguments(output_directory: Path) -> list[str]:
    return [
        "--bpf-object",
        "/trusted/process_lifecycle_v01.bpf.o",
        "--cluster",
        "white-lion",
        "--target-cgroup",
        "/sys/fs/cgroup/system.slice/test.scope",
        "--scope",
        "exact",
        "--ring-capacity-bytes",
        "1048576",
        "--drain-interval-us",
        "10000",
        "--ready-fd",
        "3",
        "--output-directory",
        str(output_directory),
        "--partial-name",
        "process.partial",
        "--final-name",
        "process.jsonl",
    ]


def replace_value(arguments: list[str], option: str, value: str) -> list[str]:
    changed = list(arguments)
    changed[changed.index(option) + 1] = value
    return changed


def test_help_documents_the_complete_trusted_input_boundary(
    collector_executable: Path,
) -> None:
    completed = run([str(collector_executable), "--help"])

    assert completed.returncode == 0
    assert completed.stderr == ""
    for option in (
        "--bpf-object",
        "--cluster",
        "--target-cgroup",
        "--scope",
        "--ring-capacity-bytes",
        "--drain-interval-us",
        "--ready-fd",
        "--output-directory",
        "--partial-name",
        "--final-name",
    ):
        assert option in completed.stdout
    assert "Slurm" not in completed.stdout
    assert "Apptainer" not in completed.stdout


def invalid_argument_sets(output_directory: Path) -> list[list[str]]:
    valid = valid_arguments(output_directory)
    missing_final = valid[:-2]
    return [
        [],
        missing_final,
        [*valid, "--unknown", "value"],
        [*valid, "--cluster", "duplicate"],
        replace_value(valid, "--cluster", ""),
        replace_value(valid, "--scope", "recursive"),
        replace_value(valid, "--ring-capacity-bytes", "12288"),
        replace_value(valid, "--ring-capacity-bytes", "not-a-number"),
        replace_value(valid, "--drain-interval-us", "0"),
        replace_value(valid, "--drain-interval-us", "1000001"),
        replace_value(valid, "--drain-interval-us", "not-a-number"),
        replace_value(valid, "--ready-fd", "2"),
        replace_value(valid, "--ready-fd", "not-a-number"),
        replace_value(valid, "--bpf-object", "relative.bpf.o"),
        replace_value(valid, "--target-cgroup", "relative/cgroup"),
        replace_value(valid, "--output-directory", "relative/output"),
        replace_value(valid, "--partial-name", "../process.partial"),
        replace_value(valid, "--final-name", "nested/process.jsonl"),
        replace_value(valid, "--final-name", "process.partial"),
    ]


def test_invalid_or_ambiguous_arguments_fail_before_creating_evidence(
    collector_executable: Path, tmp_path: Path
) -> None:
    for arguments in invalid_argument_sets(tmp_path):
        completed = run([str(collector_executable), *arguments])
        assert completed.returncode == 2, (arguments, completed.stderr)
        assert completed.stdout == ""
        assert "usage:" in completed.stderr

    assert list(tmp_path.iterdir()) == []


def test_non_root_startup_fails_before_creating_evidence(
    collector_executable: Path, tmp_path: Path
) -> None:
    if os.geteuid() == 0:
        pytest.skip("non-root startup contract requires a non-root test process")
    arguments = replace_value(
        valid_arguments(tmp_path), "--target-cgroup", "/sys/fs/cgroup"
    )
    completed = run([str(collector_executable), *arguments])

    assert completed.returncode == 3
    assert completed.stdout == ""
    assert completed.stderr.startswith("ambit-process-collector: startup failed")
    assert list(tmp_path.iterdir()) == []
