"""Five fixed LAMMPS restart chains with an in-job E1a scheduler witness."""
from __future__ import annotations

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import sys

RUN = "ambit-worker-profiles-isc-s3r1"
NODES = tuple(f"white-lion-node{n}" for n in range(4, 8))
CASES = tuple(f"s3-{n:02}" for n in range(1, 6))
APP = "/opt/ambit/lammps/bin/lmp"
IMAGE = "/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif"
PYTHON = "/usr/bin/python3.10"


def scheduler_argv(case: Path, role: str, parent: str | None = None) -> list[str]:
    if role not in {"parent", "child"} or (role == "child") != (parent is not None):
        raise ValueError("invalid fixed chain submission role")
    if parent is not None and (not parent.isascii() or not parent.isdecimal() or parent.startswith("0")):
        raise ValueError("invalid accepted parent ID")
    values = ["/usr/bin/sbatch", "--parsable", "--export=NIL", "--nodes=4", "--ntasks=8",
              "--ntasks-per-node=2", "--cpus-per-task=1", "--mem=3072M", "--time=00:04:00",
              f"--nodelist={','.join(NODES)}", f"--job-name=isc-{case.name}-{role}",
              f"--chdir={case}", f"--output={case}/{role}-%j.out", f"--error={case}/{role}-%j.err"]
    if parent:
        values.append(f"--dependency=afterok:{parent}")
    return [*values, str(case / f"{role}.sbatch")]


def write(path: Path, data: str) -> None:
    with path.open("x", encoding="utf-8") as file:
        file.write(data)
        os.fchmod(file.fileno(), 0o400)


def pin(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def mpi_step(contract: Path, work: Path, scratch: Path, input_name: str,
             app_log: str, dependencies: tuple[str, ...], pins: dict) -> str:
    from src.ambit.workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile
    from src.ambit.workflow_script_submission import step_shared_mpi_argv

    primary = contract / ("continue.in" if input_name == "validate.in" else input_name)
    checker = contract / "validate.in"
    mounts = (ReadOnlyCommandFile(primary, pin(primary), f"/inputs/{primary.name}"),
              ReadOnlyCommandFile(checker, pin(checker), "/checker/validate.in"))
    source = mounts[1] if input_name == "validate.in" else mounts[0]
    env = CommandEnvironment(run_id="isc-s3-" + work.name, runtime=Path("/usr/bin/apptainer"),
                             runtime_sha256=pins["/usr/bin/apptainer"], image=Path(IMAGE),
                             image_sha256=pins[IMAGE], workspace=work, scratch=scratch,
                             read_only_files=mounts, maximum_seconds=120, maximum_output_bytes=262144)
    mpi = step_shared_mpi_argv(env, (APP, "-in", source.destination, "-log", f"/work/{app_log}"),
                               work=work, scratch=scratch, ranks_per_node=2,
                               qualification_read_only_binds=dependencies)
    step = ("/usr/local/bin/flexcluster-ambit-srun", "noaa-deny", "--mpi=pmi2", "--nodes=4", "--ntasks=8",
            "--ntasks-per-node=2", "--cpus-per-task=1", "--cpu-bind=cores", "--", "/usr/bin/bash", "-c",
            mpi, "isc-s3-rank")
    return "IFS= read -r nonce < /proc/sys/kernel/random/uuid\n" + shlex.join(step) + ' "$nonce"'


def validate(work: Path, contract: Path, specification: dict) -> dict:
    from src.ambit.lammps_task_oracle import LammpsTaskSpecification, evaluate_lammps_task

    task = contract / "continue.in"
    spec = LammpsTaskSpecification(**dict(specification, input_sha256=pin(task),
          expected_processor_grid=tuple(specification["expected_processor_grid"])))
    def payload(name: str) -> bytes | None:
        file = work / name
        return file.read_bytes() if file.is_file() else None
    return asdict(evaluate_lammps_task(
        specification=spec, input_payload=task.read_bytes(), log_payload=payload("log.lammps") or b"",
        final_data_payload=payload("final.data"), restart_payload=payload("final.restart"),
        restart_validation_log_payload=payload("restart-validation.log"),
        restart_validation_returncode=int(payload("check.rc") or b"125"),
        restart_validation_stderr_payload=payload("check.stderr") or b"",
        execution_returncode=int(payload("science.rc") or b"125"),
        launcher_stderr_payload=payload("science.stderr") or b"",
    ))


def prepare_case(case: Path, contract: Path, pins: dict) -> None:
    case.mkdir(mode=0o700)
    parent, child = (case / role for role in ("parent", "child"))
    for folder in (parent, child, case / "parent-scratch", case / "child-scratch"):
        folder.mkdir(mode=0o700)
    parent_step = mpi_step(contract, parent, case / "parent-scratch", "seed.in", "log.lammps", (), pins)
    child_step = mpi_step(contract, child, case / "child-scratch", "continue.in", "log.lammps",
                          (f"{parent}:/seed:ro",), pins)
    child_check = mpi_step(contract, child, case / "child-scratch", "validate.in", "restart-validation.log", (), pins)
    nested = ["/usr/bin/srun", "--nodes=1", "--ntasks=1", f"--nodelist={NODES[0]}",
              PYTHON, str(contract / "chain.py"), "nested", str(case)]
    write(case / "parent.sbatch", "#!/bin/bash\nset -eu\n" + parent_step + "\n" +
          "test -s " + shlex.quote(str(parent / "final.restart")) + "\nexec " + shlex.join(nested) + "\n")
    quote = lambda name: shlex.quote(str(child / name))
    write(case / "child.sbatch", "#!/bin/bash\nset -u\n" + child_step +
          f" >{quote('science.stdout')} 2>{quote('science.stderr')}\n"
          f'rc=$?; printf "%s\\n" "$rc" >{quote("science.rc")}; [ "$rc" -eq 0 ] || exit "$rc"\n' +
          child_check + f" >{quote('check.stdout')} 2>{quote('check.stderr')}\n" +
          f'rc=$?; printf "%s\\n" "$rc" >{quote("check.rc")}; exit "$rc"\n')


def nested(case: Path) -> None:
    if case.parent != Path("/nfshome/user_srishti") / RUN or case.name not in CASES:
        raise ValueError("unapproved continuation")
    if os.uname().nodename != NODES[0] or os.environ["SLURM_PROCID"] != "0":
        raise ValueError("in-job submit step landed outside its fixed placement")
    helpers = runpy.run_path(str(case.parent / "contract" / "e1a.py"))
    parent = os.environ["SLURM_JOB_ID"]
    start = helpers["clock_sample"]()
    child = helpers["submit"](case, "child", scheduler_argv(case, "child", parent))
    helpers["publish"](case / "injob-context.json", dict(parent=parent, child=child, start=start,
                       submit_step=os.environ["SLURM_STEP_ID"], rank=0))


def controller(runtime: str, runtime_pin: str) -> None:
    if os.getuid() == 0 or os.uname().nodename != "white-lion-login" or pin(Path(runtime)) != runtime_pin:
        raise ValueError("unexpected fixed controller or oracle runtime")
    sys.path.insert(0, runtime)
    data = json.load(sys.stdin)
    root = Path("/nfshome/user_srishti") / RUN
    for path, digest in data["runtime_pins"].items():
        if pin(Path(path)) != digest:
            raise ValueError(f"S3 runtime differs for {path}")
    root.mkdir(mode=0o700)
    contract = root / "contract"
    contract.mkdir(mode=0o700)
    for name, value in data["sources"].items():
        write(contract / name, value)
    helpers = runpy.run_path(str(contract / "e1a.py"))
    publish = helpers["publish"]
    publish(root / "fixed-plan.json", dict(cases=CASES, nodes=NODES, phases=[2000, 3000],
                                          sources={p.name:pin(p) for p in sorted(contract.iterdir())}))
    rows = []
    for name in CASES:
        case = root / name
        prepare_case(case, contract, data["runtime_pins"])
        row = dict(case=name, run_id=f"{RUN}/{name}", nodes=NODES)
        try:
            parent = helpers["submit"](case, "parent", scheduler_argv(case, "parent"))
            row["parent"] = parent
            publish(case / "returned-tool-result.json", {"stdout": parent + "\n"})
            row["parent_state"] = helpers["wait_terminal"](case, parent)
            receipt = case / "child-submit.json"
            if receipt.is_file():
                child = row["child"] = helpers["job_id"](json.loads(receipt.read_bytes()))
                row["child_state"] = helpers["wait_terminal"](case, child)
            row["science"] = validate(case / "child", contract, data["specification"])
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            row["error"] = str(error)
        publish(case / "result.json", row)
        rows.append(row)
        if "parent" not in row:
            break
    publish(root / "controller-result.json", {"cases": rows})
    print(json.dumps({"cases": rows}, sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "nested":
        nested(Path(sys.argv[2]))
    else:
        controller(*sys.argv[1:])
