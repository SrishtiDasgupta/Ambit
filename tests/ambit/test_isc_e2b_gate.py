from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import pytest

from src.ambit.isc_e2b_gate import publish_gate, timer_source


def test_publish_gate_exposes_completed_readable_marker_once(tmp_path: Path) -> None:
    marker = tmp_path / "ready"
    publish_gate(marker, "42")
    assert marker.read_bytes() == b"42\n"
    assert stat.S_IMODE(marker.stat().st_mode) == 0o444
    with pytest.raises(FileExistsError):
        publish_gate(marker, "43")
    assert marker.read_bytes() == b"42\n"
    assert list(tmp_path.iterdir()) == [marker]


def test_timer_waits_for_exact_job_and_excludes_both_gates(tmp_path: Path) -> None:
    gates = tmp_path / "gates"
    gates.mkdir()
    host = "white-lion-node1"
    timer = tmp_path / "timer.py"
    timer.write_text(timer_source(gates, (host,), timeout=3))
    proc = subprocess.Popen(
        [sys.executable, str(timer), sys.executable, "-c", "pass"],
        cwd=tmp_path,
        env={**os.environ, "SLURM_JOB_ID": "42"},
    )

    def release() -> None:
        before = gates / f"before-{host}"
        until = time.monotonic() + 2
        while not (tmp_path / "gate-before.json").is_file() and time.monotonic() < until:
            time.sleep(.02)
        assert json.loads((tmp_path / "gate-before.json").read_bytes())["job"] == "42"
        before.write_text("41\n")
        time.sleep(0.12)
        assert not (tmp_path / "scientific-timing.json").exists()
        before.write_text("42\n")
        until = time.monotonic() + 2
        while not (tmp_path / "scientific-timing.json").exists() and time.monotonic() < until:
            time.sleep(.02)
        assert proc.poll() is None
        until = time.monotonic() + 2
        while not (tmp_path / "gate-after.json").is_file() and time.monotonic() < until:
            time.sleep(.02)
        assert json.loads((tmp_path / "gate-after.json").read_bytes())["job"] == "42"
        (gates / f"after-{host}").write_text("42\n")

    with ThreadPoolExecutor() as pool:
        result = pool.submit(release)
        assert proc.wait(timeout=5) == 0
        result.result()
    receipt = json.loads((tmp_path / "scientific-timing.json").read_bytes())
    gaps = json.loads((tmp_path / "e2b-gate-timing.json").read_bytes())
    assert receipt["job"] == gaps["job"] == "42"
    assert receipt["end_ns"] > receipt["start_ns"]
    assert gaps["before_ns"] >= 100_000_000
    assert gaps["after_ns"] > 0
