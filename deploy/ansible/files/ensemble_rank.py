"""Witness site policy, then exec the science process with the selected group."""
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, "/contract")
from worker_policy import check_worker_view, publish
from workflow import process_witness


if __name__ == "__main__":
    profile, project, relative, probe_url, source, *members = sys.argv[1:]
    rank = int(os.environ["SLURM_PROCID"])
    work = Path("/work")
    check_worker_view(profile, project, relative, work, rank, probe_url)
    command = ["/usr/bin/python3", "-I", "-B", "/contract/ensemble_model.py", source, *members]
    publish(work / f"science-begin-{rank}.json", dict(job_id=os.environ["SLURM_JOB_ID"],
            step_id=os.environ["SLURM_STEP_ID"], profile=profile, rank=rank,
            host=socket.gethostname(), argv=command, process_begin=process_witness()))
    os.execv(command[0], command)
