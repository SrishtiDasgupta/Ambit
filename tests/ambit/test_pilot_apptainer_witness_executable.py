from __future__ import annotations

import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires Linux and json-c",
)

ROOT = Path(__file__).parents[2]
WITNESS = ROOT / "src" / "ambit" / "pilot_apptainer_witness"
GATE = ROOT / "src" / "ambit" / "pilot_gate"
SOURCES = [
    WITNESS / "witness_main_v01.c",
    WITNESS / "witness_json_v01.c",
    GATE / "gate_store_v01.c",
    GATE / "gate_wait_v01.c",
]
RUN_ID = "apptainer-witness-test-001"
NONCE = "a" * 64
SIF_SHA = "b" * 64
COMMAND_SHA = "c" * 64


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


@pytest.fixture(scope="module")
def witness_executable(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build = tmp_path_factory.mktemp("pilot_apptainer_witness")
    dependencies = run(["pkg-config", "--cflags", "--libs", "json-c"])
    assert dependencies.returncode == 0, dependencies.stderr
    executable = build / "ambit-container-witness-v01"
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
            str(WITNESS),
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


def arguments(root: Path, marker: Path) -> list[str]:
    return [
        "--coordination-root",
        str(root),
        "--run-id",
        RUN_ID,
        "--nonce",
        NONCE,
        "--invocation-ordinal",
        "1",
        "--sif-sha256",
        SIF_SHA,
        "--command-argv-sha256",
        COMMAND_SHA,
        "--",
        "/usr/bin/touch",
        str(marker),
    ]


def await_ready(root: Path) -> dict[str, object]:
    ready = root / "invocation-ready.json"
    deadline = time.monotonic() + 5
    while not ready.exists():
        assert time.monotonic() < deadline, "witness did not publish readiness"
        time.sleep(0.01)
    payload = ready.read_bytes()
    assert payload.endswith(b"\n")
    assert json.dumps(
        json.loads(payload), sort_keys=True, separators=(",", ":")
    ).encode() + b"\n" == payload
    return json.loads(payload)


def release_payload(*, invocation_identity: str) -> bytes:
    value = {
        "command_argv_sha256": COMMAND_SHA,
        "invocation_identity": invocation_identity,
        "invocation_ordinal": 1,
        "nonce": NONCE,
        "record_type": "invocation-release",
        "run_id": RUN_ID,
        "schema_version": "ambit.pilot-apptainer-invocation-barrier/v0.1",
        "sif_sha256": SIF_SHA,
    }
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode() + b"\n"


def test_help_freezes_the_complete_witness_boundary(
    witness_executable: Path,
) -> None:
    completed = run([str(witness_executable), "--help"])

    assert completed.returncode == 0
    assert completed.stderr == ""
    for item in (
        "--coordination-root ABSOLUTE_PATH",
        "--run-id RUN_ID",
        "--nonce 64_HEX",
        "--invocation-ordinal POSITIVE_INTEGER",
        "--sif-sha256 64_HEX",
        "--command-argv-sha256 64_HEX",
        "-- ABSOLUTE_COMMAND [ARG ...]",
    ):
        assert item in completed.stdout


def test_invalid_cli_creates_no_barrier_files(
    witness_executable: Path, tmp_path: Path
) -> None:
    root = tmp_path / "invalid"
    root.mkdir(mode=0o700)
    completed = run(
        [str(witness_executable), *arguments(root, tmp_path / "never")[:-2]]
    )

    assert completed.returncode == 64
    assert list(root.iterdir()) == []


def test_witness_publishes_only_rendezvous_then_executes_after_bound_release(
    witness_executable: Path, tmp_path: Path
) -> None:
    root = tmp_path / "success"
    root.mkdir(mode=0o700)
    marker = tmp_path / "worker-executed"
    process = subprocess.Popen(
        [str(witness_executable), *arguments(root, marker)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        ready = await_ready(root)
        assert ready == {
            "command_argv_sha256": COMMAND_SHA,
            "invocation_ordinal": 1,
            "nonce": NONCE,
            "record_type": "invocation-ready",
            "run_id": RUN_ID,
            "schema_version": "ambit.pilot-apptainer-invocation-barrier/v0.1",
            "sif_sha256": SIF_SHA,
        }
        assert not marker.exists()
        release = root / "invocation-release.json"
        release.write_bytes(
            release_payload(
                invocation_identity="apptainer-invocation-sha256:" + "d" * 64
            )
        )
        release.chmod(0o600)
        stdout, stderr = process.communicate(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=2)

    assert process.returncode == 0, stderr
    assert stdout == ""
    assert stderr == ""
    assert marker.is_file()


def test_witness_rejects_release_for_another_invocation(
    witness_executable: Path, tmp_path: Path
) -> None:
    root = tmp_path / "rejected"
    root.mkdir(mode=0o700)
    marker = tmp_path / "must-not-run"
    process = subprocess.Popen(
        [str(witness_executable), *arguments(root, marker)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        await_ready(root)
        payload = json.loads(release_payload(
            invocation_identity="apptainer-invocation-sha256:" + "d" * 64
        ))
        payload["sif_sha256"] = "e" * 64
        release = root / "invocation-release.json"
        release.write_bytes(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            + b"\n"
        )
        release.chmod(0o600)
        _stdout, _stderr = process.communicate(timeout=5)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=2)

    assert process.returncode != 0
    assert not marker.exists()
