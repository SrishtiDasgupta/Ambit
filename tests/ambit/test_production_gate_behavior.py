from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import pytest

from src.ambit.schemas.production_workload_barrier import (
    ProductionChannelPrecondition,
    ProductionWorkloadRelease,
    derive_command_argv_sha256,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)
from src.ambit.storage.json_production_workload_barrier import (
    encode_production_workload_release,
    read_production_workload_ready,
    write_production_workload_release,
)


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"),
    reason="requires Linux /proc, cgroup v2, json-c, and OpenSSL",
)

ROOT = Path(__file__).parents[2]
GATE = ROOT / "src" / "ambit" / "production_gate"
PILOT_SUPPORT = ROOT / "src" / "ambit" / "pilot_gate"
SOURCES = (
    GATE / "gate_main_v01.c",
    GATE / "gate_json_v01.c",
    PILOT_SUPPORT / "gate_identity_linux_v01.c",
    PILOT_SUPPORT / "gate_store_v01.c",
    PILOT_SUPPORT / "gate_wait_v01.c",
)
RUN_ID = "production-gate-behavior-001"
NONCE = "a" * 64
EPOCH = "compatibility-sha256:" + "b" * 64
MANIFEST = "c" * 64
CLUSTER = "white-lion"


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


@pytest.fixture(scope="module")
def gate_executable(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build = tmp_path_factory.mktemp("production_gate_behavior")
    dependencies = run(["pkg-config", "--cflags", "--libs", "json-c", "openssl"])
    assert dependencies.returncode == 0, dependencies.stderr
    executable = build / "ambit-production-gate-v01"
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
            "-I",
            str(PILOT_SUPPORT),
            *(str(source) for source in SOURCES),
            "-o",
            str(executable),
            *shlex.split(dependencies.stdout),
        ]
    )
    assert compiled.returncode == 0, compiled.stderr
    return executable


@contextmanager
def started_gate(
    gate_executable: Path,
    root: Path,
    sif: Path,
    command: tuple[str, ...],
) -> Iterator[subprocess.Popen[str]]:
    environment = os.environ.copy()
    environment["SLURM_JOB_ID"] = "4242"
    environment["SLURM_STEP_ID"] = "0"
    process = subprocess.Popen(
        [
            str(gate_executable),
            "--coordination-root",
            str(root),
            "--run-id",
            RUN_ID,
            "--nonce",
            NONCE,
            "--cluster-name",
            CLUSTER,
            "--sif-path",
            str(sif),
            "--sif-sha256",
            hashlib.sha256(sif.read_bytes()).hexdigest(),
            "--",
            *command,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=environment,
    )
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)


def await_ready(root: Path):
    path = root / "workload-ready.json"
    deadline = time.monotonic() + 5
    while not path.exists():
        assert time.monotonic() < deadline, "production gate did not publish readiness"
        time.sleep(0.01)
    return read_production_workload_ready(path)


def require_production_cgroup() -> None:
    cgroup = Path("/proc/self/cgroup").read_text(encoding="ascii").strip()
    if cgroup == "0::/":
        pytest.skip("runner is not inside a non-root cgroup-v2 scope")


def release_for(ready, command: tuple[str, ...]) -> ProductionWorkloadRelease:
    return ProductionWorkloadRelease(
        run_id=RUN_ID,
        nonce=NONCE,
        created_at_utc=datetime.now(timezone.utc),
        subject_sha256=production_runtime_subject_sha256(ready.subject),
        compatibility_epoch_id=EPOCH,
        compatibility_manifest_sha256=MANIFEST,
        sif_sha256=ready.sif_sha256,
        command_argv=command,
        command_argv_sha256=derive_command_argv_sha256(command),
        channel_preconditions=tuple(
            ProductionChannelPrecondition(
                channel=channel,
                evidence_sha256=f"{index + 1:x}" * 64,
            )
            for index, channel in enumerate(SensorChannel)
        ),
    )


def test_gate_executes_only_after_an_exact_seven_channel_release(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    require_production_cgroup()
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    sif = tmp_path / "qualified.sif"
    sif.write_bytes(b"qualified production image\n")
    marker = tmp_path / "executed"
    command = ("/usr/bin/touch", str(marker))

    with started_gate(gate_executable, root, sif, command) as gate:
        ready = await_ready(root)
        assert ready.run_id == RUN_ID
        assert ready.nonce == NONCE
        assert ready.subject.job_id == 4242
        assert ready.subject.step_id == "4242.0"
        assert ready.subject.pid == ready.subject.tgid == gate.pid
        assert ready.subject.executable_sha256 == hashlib.sha256(
            gate_executable.read_bytes()
        ).hexdigest()
        assert ready.command_argv_sha256 == derive_command_argv_sha256(command)
        write_production_workload_release(
            root / "workload-release.json", release_for(ready, command)
        )
        stdout, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 0, stderr
    assert stdout == ""
    assert stderr == ""
    assert marker.is_file()


def test_gate_rejects_a_release_for_a_different_command(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    require_production_cgroup()
    root = tmp_path / "changed-command"
    root.mkdir(mode=0o700)
    sif = tmp_path / "qualified.sif"
    sif.write_bytes(b"qualified production image\n")
    marker = tmp_path / "must-not-execute"
    command = ("/usr/bin/touch", str(marker))

    with started_gate(gate_executable, root, sif, command) as gate:
        ready = await_ready(root)
        other = ("/usr/bin/true",)
        write_production_workload_release(
            root / "workload-release.json", release_for(ready, other)
        )
        _, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 70, stderr
    assert not marker.exists()


def test_gate_rejects_a_release_for_a_different_subject(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    require_production_cgroup()
    root = tmp_path / "changed-subject"
    root.mkdir(mode=0o700)
    sif = tmp_path / "qualified.sif"
    sif.write_bytes(b"qualified production image\n")
    marker = tmp_path / "must-not-execute"
    command = ("/usr/bin/touch", str(marker))

    with started_gate(gate_executable, root, sif, command) as gate:
        ready = await_ready(root)
        changed = replace(release_for(ready, command), subject_sha256="f" * 64)
        write_production_workload_release(root / "workload-release.json", changed)
        _, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 70, stderr
    assert not marker.exists()


def test_gate_rejects_a_release_missing_one_channel(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    require_production_cgroup()
    root = tmp_path / "missing-channel"
    root.mkdir(mode=0o700)
    sif = tmp_path / "qualified.sif"
    sif.write_bytes(b"qualified production image\n")
    marker = tmp_path / "must-not-execute"
    command = ("/usr/bin/touch", str(marker))

    with started_gate(gate_executable, root, sif, command) as gate:
        ready = await_ready(root)
        document = json.loads(
            encode_production_workload_release(release_for(ready, command))
        )
        document["channel_preconditions"].pop()
        payload = (
            json.dumps(document, separators=(",", ":"), sort_keys=True) + "\n"
        ).encode("ascii")
        release_path = root / "workload-release.json"
        partial = root / ".workload-release.json.partial"
        partial.write_bytes(payload)
        partial.chmod(0o600)
        partial.replace(release_path)
        _, stderr = gate.communicate(timeout=5)

    assert gate.returncode == 70, stderr
    assert not marker.exists()


def test_invalid_cli_fails_before_publishing_readiness(
    gate_executable: Path,
    tmp_path: Path,
) -> None:
    root = tmp_path / "invalid"
    root.mkdir(mode=0o700)
    completed = run([str(gate_executable), "--coordination-root", str(root)])

    assert completed.returncode == 64
    assert "usage:" in completed.stderr
    assert list(root.iterdir()) == []
