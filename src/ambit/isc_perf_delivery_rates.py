"""Run the fixed rate grid once per profile and host during Window P."""
import os
from pathlib import Path
import subprocess
import sys
import time

from .isc_perf_micro_schedule import fixed_cells
from .isc_perf_probe import START, STOP


def run(attempt: str) -> None:
    for host, profile in fixed_cells("p3"):
        if not START <= time.time() < STOP - 1200:
            raise TimeoutError("insufficient time for another rate block")
        root = Path("temp/isc-p3-rates") / host / f"{profile}-{attempt}"
        root.mkdir(parents=True, exist_ok=False)
        with (root / "ansible.log").open("xb") as log:
            subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh", "deploy/ansible/isc_perf_delivery_rate_v01.yml",
                            "-e", "perf_mode=" + profile, "-e", "perf_attempt=" + attempt],
                           stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=host), check=True)


if __name__ == "__main__":
    run(sys.argv[1])
