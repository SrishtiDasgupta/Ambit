"""Fresh captures for operations whose mixed block started with a degraded profile."""
from pathlib import Path
import json
import os
import subprocess
import time

from .isc_perf_micro_schedule import accepted, fixed_cells
from .isc_perf_probe import HOSTS, MODES, START, STOP


def needed() -> list:
    cells = []
    temp = Path("temp")
    for host, mode in fixed_cells("p3"):
        folder, = (p for p in temp.glob(f"isc-p3-*/{host}") if accepted(p.parent, host, mode))
        expected = set(json.loads((folder / "pids.json").read_bytes()))
        for i, operation in enumerate(MODES):
            evidence = json.loads((folder / (operation+".json")).read_bytes())
            if set(evidence["bpf_before"]) != expected:
                label = "l" if host == HOSTS[0] else "n"
                cells.append((host, mode, operation, f"s-{label}{mode[0]}-{i}-01"))
    return cells


def run() -> None:
    for host, mode, operation, name in needed():
        if not START <= time.time() < STOP - 1200:
            raise TimeoutError("insufficient remaining time")
        with (Path("temp") / f"isc-p3-{name}.log").open("xb") as log:
            subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh", "deploy/ansible/isc_perf_micro_v01.yml",
                    "-e", "perf_series=p3", "-e", f"perf_attempt={name}", "-e", f"perf_operation={operation}",
                    "-e", f"perf_mode={mode}"], env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=host), stdout=log,
                    stderr=subprocess.STDOUT, check=True)


if __name__ == "__main__":
    run()
