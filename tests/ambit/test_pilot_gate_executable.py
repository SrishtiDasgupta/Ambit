from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires Linux /proc, cgroup v2, json-c, and OpenSSL",
)

ROOT = Path(__file__).parents[2]
GATE = ROOT / "src" / "ambit" / "pilot_gate"
SOURCES = [
    GATE / "gate_main_v01.c",
    GATE / "gate_identity_linux_v01.c",
    GATE / "gate_json_v01.c",
    GATE / "gate_store_v01.c",
    GATE / "gate_wait_v01.c",
]


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


@pytest.fixture(scope="module")
def gate_executable(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build = tmp_path_factory.mktemp("pilot_gate")
    dependencies = run(
        ["pkg-config", "--cflags", "--libs", "json-c", "openssl"]
    )
    assert dependencies.returncode == 0, dependencies.stderr
    executable = build / "ambit-pilot-gate-v01"
    compiled = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-D_POSIX_C_SOURCE=200809L",
            "-I",
            str(GATE),
            *(str(source) for source in SOURCES),
            "-o",
            str(executable),
            *shlex.split(dependencies.stdout),
        ]
    )
    assert compiled.returncode == 0, compiled.stderr
    return executable


def test_help_freezes_the_complete_gate_boundary(gate_executable: Path) -> None:
    completed = run([str(gate_executable), "--help"])

    assert completed.returncode == 0
    assert completed.stderr == ""
    for value in (
        "--mode job|step",
        "--coordination-root ABSOLUTE_PATH",
        "--run-id RUN_ID",
        "--nonce 64_HEX",
        "--cluster-name NAME",
        "--sif-path ABSOLUTE_PATH",
        "--sif-sha256 64_HEX",
        "-- ABSOLUTE_COMMAND [ARG ...]",
    ):
        assert value in completed.stdout
    assert "--timeout" not in completed.stdout
    assert "--poll" not in completed.stdout


def test_invalid_cli_fails_before_creating_coordination_files(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    base = [
        "--mode",
        "job",
        "--coordination-root",
        str(root),
        "--run-id",
        "pilot-001",
        "--nonce",
        "a" * 64,
        "--cluster-name",
        "white-lion",
        "--",
        "/usr/bin/true",
    ]
    invalid = (
        [],
        [*base[:10], "--unknown", "value", *base[10:]],
        ["--mode", "other", *base[2:]],
        [*base[:5], "../run", *base[6:]],
        [*base[:7], "A" * 64, *base[8:]],
        [*base[:-1], "relative-command"],
        [*base[:2], "--mode", "job", *base[2:]],
        [
            *base[:2],
            "--sif-path",
            "/image.sif",
            "--sif-sha256",
            "f" * 64,
            *base[2:],
        ],
    )

    for arguments in invalid:
        completed = run([str(gate_executable), *arguments])
        assert completed.returncode == 64, (arguments, completed.stderr)
        assert completed.stdout == ""
        assert "usage:" in completed.stderr
    assert list(root.iterdir()) == []
