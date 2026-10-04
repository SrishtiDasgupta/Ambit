from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from src.ambit.schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT,
    PILOT_CSV_SUMMARY_INPUT,
)


WORKER_SOURCE = (
    Path(__file__).parents[2]
    / "src"
    / "ambit"
    / "pilot"
    / "csv_summary_worker_v01.c"
)


def compile_worker(tmp_path: Path) -> Path:
    compiler = shutil.which("cc")
    assert compiler is not None
    executable = tmp_path / "pilot-csv-summary"
    command = [
        compiler,
        "-std=c11",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        str(WORKER_SOURCE),
        "-o",
        str(executable),
    ]
    if sys.platform == "darwin":
        openssl = Path("/opt/homebrew/opt/openssl@3")
        if not openssl.is_dir():
            pytest.skip("Homebrew OpenSSL 3 is unavailable")
        command[1:1] = ["-I", str(openssl / "include")]
        command += [
            "-L",
            str(openssl / "lib"),
            f"-Wl,-rpath,{openssl / 'lib'}",
        ]
    command.append("-lcrypto")
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr
    return executable


def run_worker(executable: Path, *arguments: Path) -> subprocess.CompletedProcess[bytes]:
    environment = dict(os.environ)
    environment.update({"LC_ALL": "C", "TZ": "UTC"})
    return subprocess.run(
        [str(executable), *(str(value) for value in arguments)],
        capture_output=True,
        check=False,
        env=environment,
    )


def test_worker_compiles_strictly_and_writes_only_the_exact_result(
    tmp_path: Path,
) -> None:
    executable = compile_worker(tmp_path)
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "result.json"
    input_path.write_bytes(PILOT_CSV_SUMMARY_INPUT)

    completed = run_worker(executable, input_path, output_path)

    assert completed.returncode == 0
    assert completed.stdout == b""
    assert completed.stderr == b""
    assert output_path.read_bytes() == PILOT_CSV_SUMMARY_EXPECTED_OUTPUT


def test_worker_has_stable_usage_failure(tmp_path: Path) -> None:
    executable = compile_worker(tmp_path)

    completed = run_worker(executable)

    assert completed.returncode == 64
    assert completed.stdout == b""
    assert completed.stderr == b"pilot-csv-summary: expected INPUT OUTPUT\n"


def test_worker_rejects_changed_input_without_creating_output(
    tmp_path: Path,
) -> None:
    executable = compile_worker(tmp_path)
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "result.json"
    input_path.write_bytes(b"value\n2\n4\n7\n")

    completed = run_worker(executable, input_path, output_path)

    assert completed.returncode == 65
    assert completed.stdout == b""
    assert completed.stderr == b"pilot-csv-summary: input contract mismatch\n"
    assert not output_path.exists()


def test_worker_never_overwrites_existing_output(tmp_path: Path) -> None:
    executable = compile_worker(tmp_path)
    input_path = tmp_path / "input.csv"
    output_path = tmp_path / "result.json"
    input_path.write_bytes(PILOT_CSV_SUMMARY_INPUT)
    output_path.write_bytes(b"existing\n")

    completed = run_worker(executable, input_path, output_path)

    assert completed.returncode == 73
    assert completed.stdout == b""
    assert completed.stderr == b"pilot-csv-summary: cannot create output\n"
    assert output_path.read_bytes() == b"existing\n"


def test_worker_refuses_input_and_output_symlinks(tmp_path: Path) -> None:
    executable = compile_worker(tmp_path)
    real_input = tmp_path / "real-input.csv"
    linked_input = tmp_path / "linked-input.csv"
    real_input.write_bytes(PILOT_CSV_SUMMARY_INPUT)
    linked_input.symlink_to(real_input)

    first_output = tmp_path / "first-result.json"
    input_result = run_worker(executable, linked_input, first_output)
    assert input_result.returncode == 65
    assert not first_output.exists()

    protected = tmp_path / "protected.json"
    linked_output = tmp_path / "linked-output.json"
    protected.write_bytes(b"protected\n")
    linked_output.symlink_to(protected)
    output_result = run_worker(executable, real_input, linked_output)
    assert output_result.returncode == 73
    assert protected.read_bytes() == b"protected\n"
