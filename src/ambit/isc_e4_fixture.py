"""Run the E4 four-rank capability check and preserve independent witnesses."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import socket
import subprocess
import sys
import tempfile


NODES = "white-lion-node[6-9]"
IMAGE = "/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif"
RANK = """set -eu
library=$1
work=$2
image=$3
rank=$SLURM_PROCID
case "$rank" in [0-3]) ;; *) exit 70 ;; esac
printf '{"rank":%s,"host":"%s","job":"%s","step":"%s"}\\n' \
  "$rank" "$(hostname)" "$SLURM_JOB_ID" "$SLURM_STEP_ID" > "$work/rank-$rank.identity.json"
export APPTAINERENV_SLURM_PROCID="$rank"
export APPTAINERENV_SLURM_JOB_ID="$SLURM_JOB_ID"
exec /usr/bin/apptainer exec --contain --cleanenv --no-eval --no-home \
  --no-mount home,cwd,hostfs,bind-paths --pwd /e4 \
  --bind "$library:/e4-libdarshan.so:ro" --bind "$work:/e4:rw" "$image" \
  /usr/bin/env LD_PRELOAD=/e4-libdarshan.so DARSHAN_ENABLE_NONMPI=1 DARSHAN_JOBID=SLURM_JOB_ID \
  "DARSHAN_LOGFILE=/e4/rank-$rank.darshan" /e4/fixture /e4
"""


def command(argv: list[str], timeout: int) -> dict:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    return dict(argv=argv, status=result.returncode, stdout=result.stdout, stderr=result.stderr)


def fixture(library: str, parser: str, source: Path) -> dict:
    if socket.gethostname() != "white-lion-login" or os.geteuid() == 0:
        raise ValueError("run the E4 fixture from the measured account on login")
    if any(not re.fullmatch(r"/[A-Za-z0-9._/-]+", path) for path in (library, parser)):
        raise ValueError("unvalidated Darshan runtime or parser path")
    work = Path(tempfile.mkdtemp(prefix="ambit-isc-e4-fixture-", dir="/nfshome/user_srishti"))
    compiled = command(["/usr/bin/cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-pedantic",
                        str(source), "-o", str(work / "fixture")], 60)
    output = dict(workdir=str(work), compile=compiled, source_sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    if compiled["status"]:
        return output
    for leaf in ("shared", *(f"rank-{rank}" for rank in range(4))):
        (work / leaf).write_bytes(b"x")
    batch = work / "fixture.sbatch"
    step = ["/usr/bin/srun", "--nodes=4", "--ntasks=4", "--ntasks-per-node=1", "--mpi=none",
            "--cpu-bind=cores", "--output=" + str(work / "rank-%t.stdout"),
            "--error=" + str(work / "rank-%t.stderr"), "/bin/bash", "-c", RANK, "e4-fixture",
            library, str(work), IMAGE]
    check = ["/usr/bin/srun", "--nodes=1", "--ntasks=1", "--nodelist=white-lion-node6", "--mpi=none",
             "/bin/bash", "-c", 'for log in "$1"/rank-?.darshan; do "$2" "$log" > "$log.txt" 2> "$log.stderr" || exit; done',
             "e4-parse", str(work), parser]
    batch.write_text("#!/bin/bash\nset -eu\n" + shlex.join(step) + "\n" + shlex.join(check) + "\n")
    submit = ["/usr/bin/sbatch", "--parsable", "--wait", "--nodes=4", "--ntasks=4", "--ntasks-per-node=1",
              "--nodelist=" + NODES, "--exclusive", "--time=00:07:00", "--job-name=isc-e4-fixture",
              "--output=" + str(work / "job.stdout"), "--error=" + str(work / "job.stderr"), str(batch)]
    output["submit"] = command(submit, 900)
    job = output["submit"]["stdout"].strip().split(";", 1)[0]
    if job.isdecimal():
        output["accounting"] = command(["/usr/bin/sacct", "-nP", "-j", job,
                                       "-o", "JobIDRaw,State,ExitCode,NodeList,NTasks"], 30)
    output["evidence"] = {path.name: dict(sha256=hashlib.sha256(data).hexdigest(),
                          base64=base64.b64encode(data).decode()) for path in sorted(work.iterdir())
                          if path.is_file() and (path.name.startswith("job.") or path.name.startswith("rank-")
                                                 and path.name not in {f"rank-{i}" for i in range(4)})
                          for data in [path.read_bytes()]}
    return output


if __name__ == "__main__":
    print(json.dumps(fixture(sys.argv[1], sys.argv[2], Path(sys.argv[3])), sort_keys=True))
