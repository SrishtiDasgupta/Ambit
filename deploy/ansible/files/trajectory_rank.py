"""Check the assigned site profile, then exec the selected LAMMPS rank."""
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0,"/contract")
from worker_policy import check_worker_view, publish
import workflow


def main():
    cell, project, relative, archive_object, kind = sys.argv[1:]
    rank = int(os.environ["SLURM_PROCID"])
    if kind not in ("in-run","produce","analyze"):
        raise ValueError("unsupported trajectory operation")
    work=Path("/work")
    check_worker_view(cell, project, relative, work, rank, archive_object)
    command=["/opt/ambit/lammps/bin/lmp","-in",f"/contract/{kind}.in","-log","/work/lammps.log"]
    publish(work/f"science-begin-{rank}.json",dict(job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
            profile=cell, rank=rank, host=socket.gethostname(), argv=command, process_begin=workflow.process_witness()))
    os.execv(command[0],command)


if __name__=="__main__":
    main()
