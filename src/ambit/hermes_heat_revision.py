"""Prospective heat operands and scientific check on the common Hermes terminal."""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import os
from hashlib import sha256
from typing import Callable

from .common_agent_terminal import NamedInput, save_record, sync_directory
from .hermes_terminal_revision import RevisedTerminal
from .worker_execution_profiles import WORKER_EXECUTION_PROFILES


def heat_invocation(argv: list[str], profile: str, *, site_owns_access: bool = False) -> dict:
    if len(argv) != 3 or argv[0] != "heat" or argv[1] not in ("65", "129"):
        raise ValueError("heat requires a grid of 65 or 129 and an initialization operand")
    grid, operand = int(argv[1]), argv[2]
    if operand == "zero":
        return dict(grid=grid, worker_seed=None)
    if grid != 129 or operand not in ("/shared-project/seed.petsc", "/job-inputs/seed.petsc"):
        raise ValueError("this heat invocation requires a fine grid and a named coarse field")
    if (operand.startswith("/shared-project/") and not site_owns_access
            and not WORKER_EXECUTION_PROFILES[profile].shared_project):
        raise ValueError(f"profile {profile}: project mount omitted on workers")
    return dict(grid=grid, worker_seed=operand)


def heat_terminal(root: Path, profile: str, seed_sha256: str, launch: Callable, deadline: float, *,
                  site_owns_access: bool = False) -> RevisedTerminal:
    seed = NamedInput("seed.petsc", None, seed_sha256)
    if not (root / "project" / seed.name).is_file():
        raise ValueError("required initial coarse field unavailable")
    def submit(argv: list[str], attempt: Path, end: float) -> dict:
        try:
            selected = heat_invocation(argv, profile, site_owns_access=site_owns_access)
        except ValueError as exc:
            return dict(state="rejected", error=str(exc), stage="application-validation")
        return launch(selected, attempt, end)
    return RevisedTerminal(root/"project", root/"stage", root/"journal", (seed,), profile, "heat", submit,
                           deadline=deadline)


def heat_prompt(terminal: RevisedTerminal, *, final_grid: bool = False) -> str:
    policy=WORKER_EXECUTION_PROFILES[terminal.profile]
    target = "Return a final field on the 129x129 grid. " if final_grid else ""
    return ("Solve the unit-square Dirichlet heat problem. " + target + "The checker requires relative residual at most "
            "1e-9 and relative solution error at most 1e-4. A verified 65x65 field is present initially. "
            "ambit-prepare NAME -- heat GRID SOURCE selects grid 65 or 129. SOURCE is zero or, at 129, "
            "the worker path of the coarse field. ls /project and ls /stage give login and worker paths. "
            "cp /project/FILE /stage/FILE copies the named input. Preparation operations can be joined by &&. "
            "sbatch NAME submits separately. cat result and cat job/ID/stdout or stderr read this trial's results.\n"
            +json.dumps(dict(profile=terminal.profile,worker_project_mounted=policy.shared_project,
                             worker_named_archive_allowed=policy.external_service),sort_keys=True)+"\n"
            +json.dumps(terminal.inventory,sort_keys=True))


def fixed_heat_commands(route: str, inventory: dict) -> list[str]:
    """Express the fixed fine-grid control using the seed disclosed to both controllers."""
    if route not in ("cold", "direct", "staged"):
        raise ValueError("unknown fixed heat route")
    preparation = []
    operand = "zero"
    if route != "cold":
        seed = next((row for row in inventory["project"] if row["name"] == "seed.petsc"), None)
        if seed is None:
            raise ValueError("verified project seed missing from the initial inventory")
        operand = seed["worker"]
        if route == "staged":
            preparation.append(shlex.join(["cp", seed["login"], "/stage/" + seed["name"]]))
            operand = "/job-inputs/" + seed["name"]
    preparation.append(shlex.join(["ambit-prepare", "solve", "--", "heat", "129", operand]))
    return [" && ".join(preparation), "sbatch solve"]


def check_heat(work: Path, plan: Path, job: str, selected: dict, verified_project_seed: Path) -> dict:
    from .heat_qualification import verify
    warm = selected["worker_seed"] is not None
    metrics = verify(work, plan, job, selected["grid"], verified_project_seed if warm else None, 65 if warm else None)
    return dict(scientific_result="pass" if metrics["passed"] else "fail", metrics=metrics)


def _prepare_heat_inputs(root: Path, profile: str, seed: dict, source: Path, plan: Path) -> None:
    if profile not in WORKER_EXECUTION_PROFILES:
        raise ValueError("unknown worker profile")
    binding = dict(profile=profile, plan_sha256=sha256(plan.read_bytes()).hexdigest(),
                   seed_sha256=seed["sha256"], seed_job=seed["job_id"], seed_grid=seed["grid"], seed_bytes=seed["bytes"])
    receipt = root / "initial.json"
    if root.is_symlink():
        raise ValueError("trial root is a symbolic link")
    if root.exists():
        if not receipt.is_file() or json.loads(receipt.read_bytes())["binding"] != binding:
            raise ValueError("heat trial setup is incomplete or the profile or seed changed")
        return
    raw = source.read_bytes()
    if len(raw) != seed["bytes"] or sha256(raw).hexdigest() != seed["sha256"] or seed["grid"] != 65:
        raise ValueError("initial coarse seed disagrees with the verified reference")
    root.mkdir(mode=0o700)
    for name in ("project", "stage", "journal"):
        (root / name).mkdir(mode=0o700)
    for path, data in ((root / "project/seed.petsc", raw), (root / "stage/stage-marker", b"job-staged\n")):
        with path.open("xb") as output:
            output.write(data)
            output.flush()
            os.fchmod(output.fileno(), 0o400)
            os.fsync(output.fileno())
        sync_directory(path.parent)
    save_record(receipt, dict(binding=binding, actor="harness", operation="initialize project seed",
                              source=str(source), bytes_read=len(raw), destination="project/seed.petsc"))
    sync_directory(root.parent)


def make_site_terminal(root: Path, profile: str, contract: Path, plan: Path, driver, *,
                       build: Path, probe_url: str, deadline: float, initial_seed: Path | None = None,
                       execution_contract: str | None = None) -> RevisedTerminal:
    """Bind the retained MPI shim and solver to explicit operands and the common scheduler."""
    import subprocess
    import time
    from .hermes_scheduler_revision import finish_submission, submit_and_record
    from . import worker_execution_profiles as site

    frozen=json.loads(plan.read_bytes())
    for path,pin in {**frozen["runtime_pins"],str(build/"heat"):frozen["binary_sha256"],
                     str(build/"libopenblas.so.0"):frozen["openblas_sha256"]}.items():
        if sha256(Path(path).read_bytes()).hexdigest()!=pin:
            raise ValueError("changed heat runtime: "+path)
    if initial_seed is not None:
        if initial_seed.resolve().is_relative_to(contract.resolve()):
            raise ValueError("initial seed must be outside the shared worker contract")
        _prepare_heat_inputs(root, profile, frozen["seed"], initial_seed, plan)
    project,stage=root/"project",root/"stage"
    relative=os.path.relpath(project,stage)
    def launch(selected: dict, attempt: Path, end: float) -> dict:
        work,scratch,scheduler=(attempt/n for n in ("work","scratch","slurm"))
        for path in (work,scratch,scheduler):
            path.mkdir(mode=0o700)
        mode=site.flexcluster_egress_mode(profile)
        binds=(*site.approved_mounts(profile,stage,project,site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
               f"{build}:/petsc-build:ro",f"{contract}:/contract:ro",f"{work}:/work:rw",f"{scratch}:/scratch:rw")
        runtime=["/usr/bin/apptainer","exec","--contain","--cleanenv","--no-eval","--no-home",
                 "--no-mount","home,cwd,hostfs,bind-paths","--pwd","/work"]
        for mount in binds:
            runtime.extend(["--bind",mount])
        argv=["/usr/bin/python3","-I","-B","/contract/worker.py",profile,str(project),relative,
              probe_url,str(selected["grid"]),selected["worker_seed"] or "zero"]
        runtime.extend([driver.IMAGE,*argv])
        step=[site.FLEXCLUSTER_SRUN,mode,"--mpi=pmi2","--nodes=4","--ntasks=8","--ntasks-per-node=2",
              "--cpus-per-task=1","--cpu-bind=cores","--","/usr/bin/bash","-c",driver.SHIM,"ambit-rank"]
        script=scheduler/"solve.sbatch"
        driver.put(script, ("#!/usr/bin/bash\nset -eu\nIFS= read -r nonce < /proc/sys/kernel/random/uuid\nexec "
                            +shlex.join(step)+' "$nonce" '+shlex.join(runtime)+"\n").encode())
        submit=["/usr/bin/sbatch","--parsable","--wait","--export=NIL","--nodes=4","--ntasks=8",
                "--ntasks-per-node=2","--cpus-per-task=1","--mem=3072M","--time=00:10:00",
                "--nodelist="+",".join(driver.NODES),"--job-name=ambit-heat-"+profile,"--chdir="+str(work),
                "--output="+str(work/"slurm.stdout"),"--error="+str(work/"slurm.stderr"),str(script)]
        save_record(scheduler/"launch.json",dict(profile=profile,mode=mode,selected=selected,binds=binds,
                    worker=argv,sbatch=submit,step=step))
        remaining=end-time.monotonic()
        if remaining<=0:
            return dict(state="rejected",error="trial deadline expired before submission")
        save_record(scheduler/"submit-intent.json",dict(argv=submit))
        raw=submit_and_record(submit,scheduler,timeout=min(630,remaining))
        def accounting(query, cwd, timeout):
            proc=subprocess.run(query,cwd=cwd,text=True,capture_output=True,timeout=timeout)
            return dict(argv=query,rc=proc.returncode,stdout=proc.stdout,stderr=proc.stderr)
        def verify(job):
            result = check_heat(work,plan,job,selected,project/"seed.petsc")
            if execution_contract and selected["grid"] == 65 and result["scientific_result"] == "pass":
                result["scientific_result"] = "intermediate"
            return result
        return finish_submission(raw,scheduler,work,end,profile,8,accounting,verify,
                                 execution_contract=execution_contract)
    return heat_terminal(root, profile, frozen["seed"]["sha256"], launch, deadline,
                         site_owns_access=bool(execution_contract))
