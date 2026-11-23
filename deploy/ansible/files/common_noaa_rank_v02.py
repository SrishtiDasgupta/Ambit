"""Execute one explicitly supplied OISST source per date under the assigned site profile."""

import json
import os
from pathlib import Path
import socket
import sys

sys.path[:0] = ["/contract", "/dependencies"]
from worker_policy import check_worker_view, publish
import workflow


def main():
    cell, route, project_host, project_relative = sys.argv[1:]
    if route != "mixed":
        raise ValueError("explicit input operands are required")
    rank, ranks = int(os.environ["SLURM_PROCID"]), int(os.environ["SLURM_NTASKS"])
    manifest, work = Path("/contract/manifest.json"), Path("/work")
    check_worker_view(cell, project_host, project_relative, work, rank, workflow.source_url(workflow.read_manifest(manifest)[0][0]))
    identity = dict(profile=cell, job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
                    rank=rank, host=socket.gethostname())
    # The probe has ended. A worker actually reads or fetches its supplied
    # operand. In mixed mode the science kernel never falls back on a miss.
    sources = json.loads(Path("/input-plan.json").read_bytes())
    requested = {day.isoformat(): sources[day.isoformat()] for day, _ in workflow.read_manifest(manifest)[rank::ranks]}
    publish(work / f"science-begin-{rank}.json", dict(**identity, input_sources=requested,
            process_begin=workflow.process_witness()))
    try:
        workflow.worker(manifest, work, route, rank, ranks, staged=Path("/job-inputs"),
                        shared=Path("/shared-project"), sources=sources, measure_inputs=True)
    finally:
        publish(work / f"science-end-{rank}.json", dict(**identity, process_end=workflow.process_witness()))


if __name__ == "__main__":
    main()
