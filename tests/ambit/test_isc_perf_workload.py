import json
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.environment_dependent
def test_native_benchmark_executes_and_counts_each_operation(tmp_path):
    compiler = shutil.which("cc")
    if not compiler:
        pytest.skip("requires a C compiler")
    binary = tmp_path / "bench"
    source = Path(__file__).resolve().parents[2] / "src/ambit/isc_perf_workload.c"
    subprocess.run([compiler, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                    str(source), "-o", str(binary)], check=True)
    modes = {"local": 2, "pipe": 2, "tcp": 2, "udp": 2, "unix": 2, "open": 2, "connect": 1, "exec": 1}
    for mode, count in modes.items():
        result = subprocess.run([binary, mode, "10", "2"], cwd=tmp_path, check=True,
                                capture_output=True, text=True, timeout=15)
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        assert len(rows) == count
        assert all(r["iterations"] == 10 and r["warmup"] == 2 and
                   0 <= r["q25_ns"] <= r["median_ns"] <= r["q75_ns"] <= r["maximum_ns"]
                   for r in rows)
        assert len({r["operation"] for r in rows}) == count
