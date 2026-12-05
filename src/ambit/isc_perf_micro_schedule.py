"""Run or resume the fixed Stage P microbenchmarks within the approved window."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from .isc_perf_probe import HOSTS, MODES, SELECTION, START, STOP


def accepted(root: Path, host: str, mode: str) -> bool:
    data = root / host
    if not (data / "report.json").is_file() or not (data / "execution.json").is_file():
        return False
    info = json.loads((data / "report.json").read_bytes())
    if root.name.startswith("isc-p3-"):
        selected = "full" if mode == "off" else mode
        manifest = root.parent / f"obs-stage-isc-p3-r3-{selected}-{host}.json"
        if not manifest.exists() or info["release"] != json.loads(manifest.read_bytes())["release_id"]:
            return False
    return (info["host"] == host and info["mode"] == mode and "error" not in info
            and info["predecessor_before"] == info["predecessor_after"]
            and json.loads((data / "execution.json").read_bytes()).get("rc") == 0
            and all((data / (name + ".json")).is_file() for name in MODES))


def fixed_cells(series: str) -> list[tuple[str, str]]:
    if series not in {"p0", "p1", "p3"}:
        raise ValueError(f"unknown benchmark series {series}")
    modes = list(SELECTION) if series == "p0" else ["off", "full"]
    if series == "p3":
        modes = ["off", "full", "default"]
    return [(host, mode) for host in HOSTS
            for mode in (modes if host == HOSTS[0] else reversed(modes))]


def run(attempt: int, *, series: str = "p0") -> None:
    for host, mode in fixed_cells(series):
        label = "login" if host == HOSTS[0] else "n4"
        slug = {"minus-transfer": "nt", "minus-dns": "nd"}.get(mode, mode)
        prefix = f"{label}-{slug}"
        if any(accepted(f, host, mode) for f in Path("temp").glob(f"isc-{series}-{prefix}-[0-9][0-9]") if f.is_dir()):
            continue
        if not START <= time.time() < STOP-1200:
            raise TimeoutError("Stage P window lacks time for a complete block")
        name = f"{prefix}-{attempt:02}"
        log = Path("temp") / f"isc-{series}-{name}.log"
        print(f"{host} {mode} {log}", flush=True)
        with log.open("xb") as out:
            proc = subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh",
                "deploy/ansible/isc_perf_micro_v01.yml", "-e", "perf_attempt=" + name, "-e", "perf_mode=" + mode,
                "-e", "perf_series=" + series],
                env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=host), stdout=out, stderr=subprocess.STDOUT)
        if proc.returncode or not accepted(Path("temp") / f"isc-{series}-{name}", host, mode):
            raise RuntimeError(f"benchmark block failed: {log}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", required=True, type=int, choices=range(1, 100))
    parser.add_argument("--series", choices=("p0", "p1", "p3"), default="p0")
    args = parser.parse_args()
    run(args.attempt, series=args.series)
