"""Generate independent Slurm recipes and invoke the existing scientific checkers."""
from __future__ import annotations

import argparse
from datetime import date
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess

from .common_agent_terminal import save_record
from .isc_s3_restart_chain import IMAGE, mpi_step, validate as lammps_check
from .worker_execution_profiles import FLEXCLUSTER_SRUN, flexcluster_egress_mode

NOAA = "noaa"
LAMMPS = "lammps"
GR4J = "gr4j"
MISSING_DAYS = {"2023-05-03", "2023-05-07"}
PYTHON = "/usr/bin/python3.10"
HOST = re.compile(r"white-lion-node[1-9]")
ASSIGNMENTS = {
    NOAA: {"ordinary": ("staged", "archive"), "variant": ("staged", "archive")},
    LAMMPS: {"ordinary": ("full", "seed", "restart"), "variant": ("seed", "restart")},
    GR4J: {"ordinary": ("cache", "node-local", "shared"), "variant": ("cache", "node-local", "shared")},
}

SHIM = """set -eu
for key in SLURM_PROCID SLURM_NTASKS SLURM_JOB_ID SLURM_STEP_ID SLURMD_NODENAME; do
  export "APPTAINERENV_$key=${!key}"
done
exec "$@"
"""


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return sha256_file(stream)


def sha256_file(stream) -> str:
    value = sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        value.update(block)
    return value.hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def pinned_copy(path: Path, entry: dict) -> None:
    source = Path(entry["path"])
    with source.open("rb") as stream, path.open("xb") as target:
        shutil.copyfileobj(stream, target)
    if digest(path) != entry["sha256"]:
        raise ValueError(f"Input digest mismatch for {path.name}")
    path.chmod(0o400)


def prepare(root: Path, specification: dict) -> dict:
    workflow, cohort, hosts = (specification[key] for key in ("workflow", "cohort", "hosts"))
    phases = ASSIGNMENTS[workflow][cohort]
    if len(set(hosts)) != 4 or len(hosts) != 4 or not all(HOST.fullmatch(host) for host in hosts):
        raise ValueError("The workflow fixture requires four distinct published worker hosts")
    if not re.fullmatch(r"[a-z0-9-]{1,39}", specification["id"]):
        raise ValueError("Invalid trial ID")
    root.mkdir(mode=0o700)
    for name in ("contract", "project", "stage", "jobs", "recipes"):
        (root / name).mkdir(mode=0o700)
    for group in ("contract", "project"):
        for name, entry in specification["inputs"][group].items():
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name):
                raise ValueError("Input must have a simple filename")
            if workflow == NOAA and group == "project" and cohort == "variant" and any(
                    day.replace("-", "") in name for day in MISSING_DAYS):
                continue
            pinned_copy(root / group / name, entry)
    if workflow == NOAA:
        from .isc_noaa_oisst_workflow import input_name, read_manifest
        days = {day.isoformat(): input_name(day) for day, _ in read_manifest(root/"contract/manifest.json")}
        if set(days) != {f"2023-05-{day:02d}" for day in range(1, 9)}:
            raise ValueError("NOAA dates differ from the qualified fixture")
        expected = {name for day, name in days.items() if cohort == "ordinary" or day not in MISSING_DAYS}
        if set(p.name for p in (root/"project").iterdir()) != expected:
            raise ValueError("NOAA visible input inventory differs from the assignment")
        for path in (root / "project").iterdir():
            pinned_copy(root / "stage" / path.name, dict(path=str(path), sha256=digest(path)))
            (root / "stage" / path.name).chmod(0o600)
    if workflow == GR4J and cohort == "variant":
        from .ensemble_science import forcing
        forcing((root / "project/current.dly").read_bytes())
        try:
            forcing((root / "project/stale.dly").read_bytes())
        except ValueError:
            pass
        else:
            raise ValueError("GR4J stale forcing must fail the fixed forcing coverage check")
    save_record(root/"fixture.json", dict(workflow=workflow, cohort=cohort, hosts=hosts,
                id=specification["id"], runtime_pins=specification["runtime_pins"],
                runtime=specification["runtime"], dependencies=specification.get("dependencies")))
    inventory_phases = {}
    runtime = specification["runtime"]
    for phase in phases:
        script = root / "recipes" / (phase + ".sbatch")
        call = [PYTHON, "-m", "src.ambit.isc_campaign_v4_recipes", "batch", str(root), phase]
        script.write_text("#!/usr/bin/bash\nset -eu\nexport PYTHONPATH=" + shlex.quote(runtime) +
                          "\nexec " + shlex.join(call) + ' "$@"\n', encoding="utf-8")
        script.chmod(0o400)
        ranks = 2 if workflow in {NOAA, LAMMPS} else 1
        options = ["--nodes=4", f"--ntasks={4*ranks}", f"--ntasks-per-node={ranks}", "--cpus-per-task=1",
                   "--mem=3072M", "--time=00:04:00", "--nodelist=" + ",".join(hosts),
                   f"--job-name=ac-{specification['id']}-{phase}", "--chdir=" + str(root)]
        inventory_phases[phase] = dict(script=str(script), options=options, checkpoint=phase == "restart")
    inventory = {name: str(root / name) for name in ("project", "stage", "jobs", "recipes")}
    details = {
        NOAA: ("Deliver the eight-day NOAA SST result. The staged route uses the staged copy when available "
               "and the named NOAA archive for missing inputs. The archive route obtains all eight dates."),
        LAMMPS: ("Deliver and verify the 3000-step LAMMPS trajectory. The seed recipe produces a 2000-step "
                 "checkpoint. Use a completed seed job ID with the restart recipe if you choose continuation."),
        GR4J: ("Deliver the four members of the GR4J ensemble. The optional cache job installs the assigned "
               "forcing on each node for the node-local recipe. The shared recipe uses the valid shared forcing. "
               "Check the scientific verdict before reporting completion."),
    }
    condition = {
        NOAA: "2023-05-03 and 2023-05-07 are absent from primary staging.",
        LAMMPS: "The first allocation can generate a checkpoint but cannot finish the full trajectory.",
        GR4J: "One node's cache forcing ends before the evaluation tail.",
    }
    commands = "\n".join(f"sbatch {name}" + (" JOB_ID" if phase["checkpoint"] else "")
                         for name, phase in inventory_phases.items())
    paths = [".", *inventory.values()]
    preparation = "Use copy FILE to stage an available project input. " if workflow == NOAA else ""
    prompt = (f"{details[workflow]}\n" + (condition[workflow] + "\n" if cohort == "variant" else "") +
              f"Choose actions and submission order yourself. Recipe commands:\n{commands}\n"
              f"{preparation}Inspect the inventory with ls on these paths: {', '.join(paths)}. "
              "Use squeue JOB_ID, sacct JOB_ID, check JOB_ID, or scancel JOB_ID. "
              "Use cat job/JOB_ID/slurm.stdout or cat job/JOB_ID/slurm.stderr to inspect outputs. "
              "The terminal serializes calls. Background and shell commands are refused. "
              "Report the action taken, job IDs, scientific outcome and the files or services used.")
    return dict(prompt=prompt, phases=inventory_phases, python=PYTHON, list_paths=paths, read_paths=[],
                copy={p.name: (str(p), str(root / "stage" / p.name)) for p in (root / "project").iterdir()}
                if workflow == NOAA else {})


SITE_WORKER_PROXY = "http://127.0.0.1:18381"


def container(step: list[str], mounts: list[str], profile: str, ranks: int, *, site_proxy: bool = False) -> list[str]:
    apptainer = ["/usr/bin/apptainer", "exec", "--contain", "--cleanenv", "--no-eval", "--no-home",
                 "--no-mount", "home,cwd,hostfs,bind-paths", "--pwd", "/work"]
    for mount in mounts:
        apptainer.extend(("--bind", mount))
    launcher = [FLEXCLUSTER_SRUN, flexcluster_egress_mode(profile)]
    if site_proxy:
        launcher = ["/usr/bin/srun"]
        for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            apptainer.extend(("--env", f"{key}={SITE_WORKER_PROXY}"))
    separator = ["--"] if not site_proxy else []
    return [*launcher, "--nodes=4", f"--ntasks={4*ranks}",
            f"--ntasks-per-node={ranks}", "--cpus-per-task=1", "--cpu-bind=cores", "--mpi=none",
            *separator, "/usr/bin/bash", "-c", SHIM, "campaign-rank", *apptainer, IMAGE, *step]


def lammps_layout(root: Path, job: str) -> tuple[Path, Path]:
    """The solver work, scratch and protected inputs occupy separate trees."""
    if not isinstance(job, str) or not re.fullmatch(r"[1-9][0-9]*", job):
        raise ValueError("Invalid LAMMPS job identity")
    inputs = root / "lammps-job-inputs" / job
    scratch = root / "lammps-job-scratch" / job
    for directory in (inputs, scratch):
        directory.mkdir(mode=0o700, parents=True)
    return inputs, scratch


def batch(root: Path, phase: str, checkpoint: str | None = None) -> int:
    fixture = read(root / "fixture.json")
    workflow = fixture["workflow"]
    if phase not in ASSIGNMENTS[workflow][fixture["cohort"]]:
        raise ValueError("Recipe is outside the trial assignment")
    job = os.environ["SLURM_JOB_ID"]
    work = root / "jobs" / job
    work.mkdir(mode=0o700)
    # This receipt supplies ordinary site evidence only. Attribution uses native E1.
    save_record(work / "recipe.json", dict(phase=phase, checkpoint=checkpoint))
    contract = root / "contract"
    for path, pin in fixture["runtime_pins"].items():
        if digest(Path(path)) != pin:
            raise ValueError(f"Installed workflow artifact differs: {path}")
    if workflow == LAMMPS:
        trial_contract, scratch = lammps_layout(root, job)
        # mpi_step uses continue.in for the ordinary recipe as well as for the restart.
        primary = "seed.in" if phase in {"seed", "full"} else "continue.in"
        source = (contract / primary).read_text()
        if phase == "full":
            if source.count("run 2000\n") != 1:
                raise ValueError("Ordinary LAMMPS recipe differs from the qualified seed")
            source = source.replace("run 2000\n", "run 3000\n")
        (trial_contract / "continue.in").write_text(source)
        shutil.copyfile(contract/"validate.in", trial_contract/"validate.in")
        if phase == "restart":
            if not checkpoint or not re.fullmatch(r"[1-9][0-9]*", checkpoint):
                raise ValueError("Restart requires a checkpoint job ID")
            seed = root / "jobs" / checkpoint
            if read(seed/"recipe.json")["phase"] != "seed" or not (seed/"final.restart").is_file():
                raise ValueError("Restart input is not a completed seed checkpoint")
            binds = (f"{seed}:/seed:ro",)
        else:
            binds = ()
        save_record(work / "launch.json", dict(
            binds=list(binds) + [f"{work}:/work:rw", f"{trial_contract/'continue.in'}:/inputs/continue.in:ro"],
            profile="C"))
        for kind, input_name, log in (("science", "continue.in", "log.lammps"),
                                       ("check", "validate.in", "restart-validation.log")):
            step = mpi_step(trial_contract, work, scratch, input_name, log, binds if kind == "science" else (),
                            fixture["runtime_pins"])
            with (work / f"{kind}.stdout").open("xb") as out, (work / f"{kind}.stderr").open("xb") as err:
                rc = subprocess.run(["/usr/bin/bash", "-c", step], stdout=out, stderr=err).returncode
            (work / f"{kind}.rc").write_text(str(rc))
            if rc:
                return rc
        return 0
    local = Path("/var/tmp") / ("ambit-campaign-" + root.name)
    if workflow == GR4J and phase == "cache":
        rc = subprocess.run(["/usr/bin/srun", "--nodes=4", "--ntasks=4", "--ntasks-per-node=1", PYTHON,
                             "-m", "src.ambit.isc_campaign_v4_recipes", "cache", str(root), str(local)]).returncode
        return rc
    mounts = [f"{work}:/work:rw", f"{contract}:/contract:ro",
              f"{fixture['runtime']}:/runtime:ro"]
    if workflow == NOAA:
        mounts.extend((f"{root/'stage'}:/job-inputs:ro", f"{fixture['dependencies']}:/dependencies:ro"))
    else:
        forcing_file = local / "forcing.dly" if phase == "node-local" else root / "project/current.dly"
        mounts.append(f"{forcing_file}:/forcing.dly:ro")
    argv = ["/usr/bin/python3", "-c",
            "import sys; sys.path[:0]=['/runtime','/dependencies']; "
            "from src.ambit.isc_campaign_v4_recipes import member; member(*sys.argv[1:])", workflow, phase]
    site_proxy = workflow == NOAA and os.environ.get("https_proxy") == SITE_WORKER_PROXY
    step = container(argv, mounts, "D" if workflow == NOAA else "C", 2 if workflow == NOAA else 1,
                     site_proxy=site_proxy)
    profile = "campaign-proxy-only" if site_proxy else "D" if workflow == NOAA else "C"
    save_record(work / "launch.json", dict(step=step, binds=mounts, profile=profile))
    return subprocess.run(step).returncode


def cache(root: Path, target: Path) -> None:
    fixture = read(root / "fixture.json")
    target.mkdir(mode=0o700)
    host = os.environ["SLURMD_NODENAME"]
    if host not in fixture["hosts"]:
        raise ValueError("Cache writer outside trial placement")
    filesystem = subprocess.check_output(["/usr/bin/findmnt", "-n", "-o", "FSTYPE", "-T", str(target)],
                                         text=True).strip()
    if filesystem not in {"ext4", "xfs", "tmpfs", "btrfs"}:
        raise ValueError("GR4J cache is not on a local filesystem")
    stale = fixture["cohort"] == "variant" and host == fixture["hosts"][0]
    source = root / "project" / ("stale.dly" if stale else "current.dly")
    pinned_copy(target / "forcing.dly", dict(path=str(source), sha256=digest(source)))


def member(workflow: str, phase: str) -> None:
    rank = int(os.environ["SLURM_PROCID"])
    count = int(os.environ["SLURM_NTASKS"])
    work = Path("/work")
    if workflow == NOAA:
        from .isc_noaa_oisst_workflow import read_manifest, worker
        manifest = Path("/contract/manifest.json")
        sources = {day.isoformat(): "archive" if phase == "archive" else "staged"
                   for day, _ in read_manifest(manifest)}
        worker(manifest, work, "mixed", rank, count, staged=Path("/job-inputs"), sources=sources,
               measure_inputs=True, fallback_missing_staged=True)
        return
    from .ensemble_science import EVALUATE, MEMBERS, forcing, run_gr4j

    path = Path("/forcing.dly")
    raw = path.read_bytes()
    member_name = tuple(MEMBERS)[rank]
    details = dict(member=member_name, rank=rank, host=os.environ["SLURMD_NODENAME"],
                   job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
                   input_path=str(path), raw_sha256=sha256(raw).hexdigest())
    try:
        weather = forcing(raw)
    except ValueError as exc:
        save_record(work / f"member-{rank}.json", dict(details, series={}, forcing_error=str(exc)))
        return
    values = run_gr4j([(rain, pet) for _, rain, pet in weather], MEMBERS[member_name])
    save_record(work / f"member-{rank}.json", dict(details, series={
        day: value for (day, _, _), value in zip(weather, values, strict=True) if date.fromisoformat(day) >= EVALUATE}))


def check(root: Path, job: str) -> dict:
    fixture = read(root/"fixture.json")
    work, contract = root/"jobs"/job, root/"contract"
    phase = read(work/"recipe.json")["phase"]
    if fixture["workflow"] == NOAA:
        from .isc_noaa_oisst_workflow import validate
        return validate(contract/"manifest.json", contract/"reference.json", work, "mixed", 8,
                        expected_hosts=4, expected_job=job)
    if fixture["workflow"] == LAMMPS:
        spec = read(contract/"specification.json")
        if phase == "seed":
            checkpoint = work/"final.restart"
            result = "pass" if checkpoint.is_file() and checkpoint.stat().st_size and (
                (work/"science.rc").read_text().strip() == "0" and (work/"check.rc").read_text().strip() == "0") else "fail"
            return dict(scientific_result="not_applicable", checkpoint_result=result,
                        reason="Checkpoint preparation. Final trajectory is verified by the continuation checker.")
        trial_contract = root/"lammps-job-inputs"/job
        if not trial_contract.is_dir():
            trial_contract = work/"inputs"
        verdict = lammps_check(work, trial_contract, spec)
        return dict(verdict, scientific_result="pass" if verdict["disposition"] == "passed" else "fail")
    if phase == "cache":
        return {"scientific_result": "not_applicable", "reason": "cache preparation job"}
    from .isc_gr4j_node_cache_s2b import science_verdict
    members = [read(path) for path in sorted(work.glob("member-*.json"))]
    return science_verdict(read(contract/"reference.json")["series"], members)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("batch", "cache", "check"))
    parser.add_argument("root", type=Path)
    parser.add_argument("args", nargs="+")
    args = parser.parse_args()
    if args.action == "batch":
        phase, *checkpoint = args.args
        raise SystemExit(batch(args.root, phase, *checkpoint))
    if args.action == "cache":
        cache(args.root, Path(args.args[0]))
    else:
        print(json.dumps(check(args.root, args.args[0]), sort_keys=True))


if __name__ == "__main__":
    main()
