"""Run unprivileged Slurm groups with the qualified policy witness and receipts."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

from . import worker_execution_profiles as site
from .common_agent_terminal import save_record
from .ensemble_controls import DIRECT, STAGED, NAME, EnsembleTerminal
from .ensemble_science import MEMBERS
from .hermes_scheduler_revision import finish_submission, submit_and_record

SINGLE_TASK = r"""
set -eu
[[ ${SLURM_PROCID-} == 0 && ${SLURM_LOCALID-} == 0 ]] || exit 64
for key in APPTAINER_BIND APPTAINER_BINDPATH APPTAINER_MOUNT SINGULARITY_BIND SINGULARITY_BINDPATH SINGULARITY_MOUNT; do
    [[ ! -v $key ]] || exit 72
done
for key in SLURM_PROCID SLURM_JOB_ID SLURM_STEP_ID; do
    [[ ${!key} =~ ^[0-9]+$ ]] || exit 64
    export "APPTAINERENV_$key=${!key}"
done
exec "$@"
"""

def object_info(path: Path) -> dict:
    stat = path.stat()
    return dict(path=str(path), inode=stat.st_ino, device=stat.st_dev, bytes=stat.st_size,
                sha256=sha256(path.read_bytes()).hexdigest())


def initialize(root: Path, raw: bytes) -> None:
    root.mkdir(mode=0o700)
    for name in ("project", "stage", "output", "journal"):
        (root / name).mkdir(mode=0o700)
    for path, payload in [(root / "project" / NAME, raw), (root / "stage/stage-marker", b"job-staged\n")]:
        path.write_bytes(payload)
        path.chmod(0o400)


def keep_completed(root: Path, work: Path, members: list[str], job: str, plan: dict) -> dict:
    completed = []
    for member in members:
        path = work / (member + "-result.json")
        if not path.is_file():
            continue
        result = json.loads(path.read_bytes())
        if ((result["member"], result["parameters"], result["job"], result["forcing_sha256"],
             result["converted_sha256"]) != (member, list(MEMBERS[member]), job,
                                            plan["forcing_sha256"], plan["converted_sha256"])):
            raise ValueError("member output identity differs")
        destination = root / "output" / (member + ".json")
        if not destination.exists():
            save_record(destination, result)
        completed.append(member)
    return dict(scientific_result="intermediate" if completed == members else "fail", completed=completed)


def make_terminal(root: Path, profile: str, package: Path, plan: dict, driver, deadline: float) -> EnsembleTerminal:
    contract = package / "contract"
    for filename, expected in plan["runtime_pins"].items():
        if driver.digest(Path(filename)) != expected:
            raise ValueError("changed ensemble runtime: " + filename)
    initialize(root, (package / "public" / NAME).read_bytes())
    project, stage = root / "project", root / "stage"

    def launch(source: str, members: list[str], attempt: Path, end: float) -> dict:
        work, scratch, scheduler = (attempt / n for n in ("work", "scratch", "slurm"))
        for path in (work, scratch, scheduler):
            path.mkdir(mode=0o700)
        if source in (DIRECT, STAGED):
            object_path = (project if source == DIRECT else stage) / NAME
            if object_path.exists():
                save_record(scheduler / "forcing-object.json", dict(actor="harness", **object_info(object_path)))
        mode = site.flexcluster_egress_mode(profile)
        binds = (*site.approved_mounts(profile, stage, project, site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
                 f"{contract}:/contract:ro", f"{work}:/work:rw", f"{scratch}:/scratch:rw")
        runtime = ["/usr/bin/apptainer", "exec", "--contain", "--cleanenv", "--no-eval", "--no-home",
                   "--no-mount", "home,cwd,hostfs,bind-paths", "--pwd", "/work", "--workdir", str(scratch)]
        for mount in binds:
            runtime += ["--bind", mount]
        worker = ["/usr/bin/python3", "-I", "-B", "/contract/worker.py", profile, str(project),
                  os.path.relpath(project, stage), plan["probe_url"], source, *members]
        runtime += [plan["image"], *worker]
        envelope = ["--nodes=1", "--ntasks=1", "--cpus-per-task=1"]
        step = [site.FLEXCLUSTER_SRUN, mode, *envelope, "--mpi=none", "--cpu-bind=cores", "--",
                "/usr/bin/bash", "-c", SINGLE_TASK, "ambit-rank"]
        script = scheduler / "ensemble.sbatch"
        driver.put(script, ("#!/usr/bin/bash\nset -eu\nexec " + shlex.join(step + runtime) + "\n").encode())
        submit = ["/usr/bin/sbatch", "--parsable", "--wait", "--export=NIL", *envelope,
                  "--mem=3072M", "--time=00:10:00", "--nodelist=white-lion-node4",
                  "--job-name=ambit-ensemble-" + profile, "--chdir=" + str(work),
                  "--output=" + str(work / "slurm.stdout"), "--error=" + str(work / "slurm.stderr"), str(script)]
        save_record(scheduler / "launch.json", dict(selected=source, members=members, binds=binds, worker=worker,
                    sbatch=submit, step=step, profile=profile, mode=mode))
        remaining = end - time.monotonic()
        if remaining <= 0:
            return dict(state="rejected", error="trial deadline expired before submission")
        save_record(scheduler / "submit-intent.json", dict(argv=submit))
        raw = submit_and_record(submit, scheduler, timeout=min(630, remaining))

        def accounting(query, cwd, timeout):
            proc = subprocess.run(query, cwd=cwd, text=True, capture_output=True, timeout=timeout)
            return dict(argv=query, rc=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)

        return finish_submission(raw, scheduler, work, end, profile, 1, accounting,
                                 lambda job: keep_completed(root, work, members, job, plan),
                                 execution_contract=plan.get("execution_contract"))

    extra = {}
    if "archive_snapshot" in plan:
        from .ensemble_controls import ARCHIVE_ADAPTER
        if plan.get("adapter_revision") != ARCHIVE_ADAPTER or not plan.get("execution_contract"):
            raise ValueError("archive inputs require the measured ensemble archive adapter")
        extra["archive_input"] = True
    return EnsembleTerminal(root, profile, plan["forcing_sha256"], launch, deadline, **extra,
                            checked_prepare=bool(plan.get("adapter_revision")),
                            site_owns_access=bool(plan.get("execution_contract")))
