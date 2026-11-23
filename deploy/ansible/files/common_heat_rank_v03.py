"""Check the assigned site profile, then exec the selected PETSc rank."""
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0,"/contract")
from worker_policy import check_worker_view, publish
import workflow


def main():
    cell, project, relative, archive_object, grid, seed = sys.argv[1:]
    rank = int(os.environ["SLURM_PROCID"])
    if grid not in ("65","129") or seed not in ("zero","/shared-project/seed.petsc","/job-inputs/seed.petsc"):
        raise ValueError("unrecognized heat invocation")
    work=Path("/work")
    check_worker_view(cell, project, relative, work, rank, archive_object)
    command=["/petsc-build/heat","-options_file","/contract/petsc.options","-ambit_grid",grid]
    if seed != "zero":
        command.extend(["-ambit_seed",seed,"-ambit_seed_grid","65"])
    publish(work/f"science-begin-{rank}.json",dict(job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
            profile=cell, rank=rank, host=socket.gethostname(), argv=command, process_begin=workflow.process_witness()))
    os.environ["OPENBLAS_NUM_THREADS"]="1"
    os.environ["LD_LIBRARY_PATH"]="/petsc-build:/opt/ambit/mpich/lib:/opt/ambit/slurm/lib"
    os.execv(command[0],command)


if __name__=="__main__":
    main()
