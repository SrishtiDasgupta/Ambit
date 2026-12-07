"""White Lion qualification of native, transitive job admission."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import re
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
LABEL = ROOT.name
SPOOL = Path("/nfshome/user_srishti") / LABEL
GATES = Path("/nfshome/ambit-isc-admission") / LABEL
IMAGE = "/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif"
ROLES = ("first", "second", "third", "outside")


def worker_host(role: str) -> str:
    return f"white-lion-node{ROLES.index(role) + 1}"


def account() -> pwd.struct_passwd:
    return pwd.getpwnam("user_srishti")


def submit(role: str, parent: str | None = None) -> str:
    options = [
        "/usr/bin/sbatch", "--parsable", "--export=NIL", "--nodes=1", "--ntasks=1",
        "--cpus-per-task=1", "--mem=1024M", "--time=00:04:00",
        f"--nodelist={worker_host(role)}", f"--job-name={LABEL}-{role}",
        f"--chdir={SPOOL}", f"--output={SPOOL / (role + '-%j.out')}",
        f"--error={SPOOL / (role + '-%j.err')}",
    ]
    if parent:
        options += [f"--dependency=afterok:{parent}", "--kill-on-invalid-dep=yes"]
    reply = subprocess.check_output([*options, str(SPOOL / f"{role}.sbatch")], text=True, timeout=20)
    match = re.fullmatch(r"([1-9][0-9]*)(?:;[^;\s]+)?\n", reply)
    if not match:
        raise ValueError(f"{role}: unexpected Slurm submission reply")
    return match[1]


def terminal(job: str) -> str:
    for _ in range(240):
        text = subprocess.check_output(["/usr/bin/sacct", "-n", "-P", "-j", job, "-o", "JobIDRaw,State,ExitCode"],
                                       text=True, timeout=10)
        for line in text.splitlines():
            fields = line.split("|")
            if len(fields) == 3 and fields[0] == job and fields[1] in {"COMPLETED", "FAILED", "CANCELLED", "TIMEOUT"}:
                return "|".join(fields)
        time.sleep(1)
    raise TimeoutError(f"{job}: accounting did not reach a terminal state")


def prepare() -> None:
    # Expose only the identities used by this fixture. The image has no slurm account.
    for database, queries in (("passwd", ("root", "slurm", str(os.getuid()))),
                              ("group", ("root", "slurm", str(os.getgid())))):
        rows = [subprocess.check_output(("/usr/bin/getent", database, value), text=True, timeout=5)
                for value in queries]
        (SPOOL / database).write_text("".join(dict.fromkeys(rows)))
    for role in ROLES:
        host = shlex.quote(worker_host(role))
        gate = shlex.quote(str(GATES))
        body = (
            f"marker={gate}/$SLURM_JOB_ID/{host}\n"
            'for ((i=0;i<200;i++)); do\n'
            '  if [[ -r "$marker" ]] && [[ $(<"$marker") == "$SLURM_JOB_ID" ]]; then break; fi\n'
            '  sleep .5\n'
            'done\n'
            '[[ -r "$marker" ]] && [[ $(<"$marker") == "$SLURM_JOB_ID" ]] || exit 70\n'
        )
        if role in {"first", "second"}:
            following = ROLES[ROLES.index(role) + 1]
            helper = str(SPOOL / "control.py")
            command = ["/usr/bin/srun", "--nodes=1", "--ntasks=1"]
            if role == "first":
                command += [
                    "/usr/bin/apptainer", "exec", "--cleanenv", "--no-home", "--bind", "/usr:/usr:ro",
                    "--bind", "/etc/slurm:/etc/slurm:ro", "--bind", "/run/munge:/run/munge:ro",
                    "--bind", "/opt/ambit/distributed-launch:/opt/ambit/distributed-launch:ro",
                    "--bind", "/opt/ambit/slurm-observer:/opt/ambit/slurm-observer:ro",
                    "--bind", f"{SPOOL / 'passwd'}:/etc/passwd:ro",
                    "--bind", f"{SPOOL / 'group'}:/etc/group:ro",
                    "--bind", f"{GATES}:{GATES}:ro", "--bind", f"{SPOOL}:{SPOOL}", IMAGE, "/usr/bin/python3.10", "-I", "-S", helper, following,
                ]
            else:
                command += ["/usr/bin/python3.10", "-I", "-S", helper, following]
            text = shlex.join(command)
            if role == "first":
                text = ("/usr/bin/srun --nodes=1 --ntasks=1 /usr/bin/bash -c "
                        + shlex.quote('export APPTAINERENV_SLURM_JOB_ID="$SLURM_JOB_ID" '
                                      'APPTAINERENV_SLURM_PROCID="$SLURM_PROCID"; exec "$@"')
                        + " isc-rank " + shlex.join(command[3:]))
            body += text + '\n/usr/bin/sleep 10\n'
        script = SPOOL / f"{role}.sbatch"
        with script.open("x") as stream:
            stream.write("#!/bin/bash\nset -euo pipefail\n" + body)
            os.fchmod(stream.fileno(), 0o400)


def controller() -> None:
    prepare()
    (SPOOL / "ready").touch(exist_ok=False)
    initial = submit("first")
    results = {"first": dict(job=initial, terminal=terminal(initial))}
    for role in ("second", "third"):
        filename = SPOOL / f"{role}-submit.json"
        if not filename.is_file():
            raise ValueError(f"{role}: no continuation receipt")
        row = json.loads(filename.read_bytes())
        results[role] = dict(row, terminal=terminal(row["job"]))
    (SPOOL / "controller-result.json").write_text(json.dumps(results, sort_keys=True))


def continuation(role: str) -> None:
    parent = os.environ.get("SLURM_JOB_ID") or os.environ.get("APPTAINERENV_SLURM_JOB_ID")
    if os.environ.get("SLURM_PROCID") != "0" or not parent:
        raise ValueError("the continuation did not run as its intended rank")
    job = submit(role, parent)
    record = dict(job=job, previous=parent, rank=0, host=os.uname().nodename,
                  container="APPTAINER_CONTAINER" in os.environ)
    (SPOOL / f"{role}-submit.json").write_text(json.dumps(record, sort_keys=True))



def operator() -> dict:
    sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]
    import isc_scope_s1_live as supervisor
    from isc_scope_e1_live import capture_worker_job, command, wait_for
    from session import write_new
    from src.ambit.isc_e1a_binding import parse_snapshot
    from src.ambit.isc_transitive_scope import ArchiveAdmission, trusted_pending

    host = os.uname().nodename
    authority = supervisor.authority_directory(GATES)
    if host == "white-lion-login":
        SPOOL.mkdir(mode=0o700)
        actor = account()
        os.chown(SPOOL, actor.pw_uid, actor.pw_gid)
        helper = SPOOL / "control.py"
        write_new(helper, Path(__file__).read_bytes(), 0o444)
        supervisor.LABEL, supervisor.SPOOL, supervisor.GATES = LABEL, SPOOL, GATES
        (ROOT / "control-input.json").touch()
        with (ROOT / "outside-job").open("xb") as result:
            outside_run = subprocess.Popen(
                ["/usr/sbin/runuser", "-u", actor.pw_name, "--", "/usr/bin/python3.10",
                 "-I", "-S", str(helper), "outside"], stdout=result)
            report = supervisor.controller(ROOT, timeout=590,
                                           pending_names=(f"{LABEL}-second", f"{LABEL}-third"))
            if report["controller_rc"] != 0 or outside_run.wait(timeout=15) != 0:
                write_new(GATES / "qualification-failed", b"controller failed\n")
                if outside_run.poll() is None:
                    outside_run.terminate()
                    outside_run.wait(timeout=10)
                return dict(report, error="qualification controller failed", stderr_excerpts={
                    path.name: path.read_text(errors="replace")[-2400:] for path in SPOOL.glob("*-*.err")
                })
        report["outside_job"] = (ROOT / "outside-job").read_text().strip()
        report["outside_terminal"] = terminal(report["outside_job"])
        return report

    role, = [role for role in ROLES if worker_host(role) == host]
    authorizer = ArchiveAdmission(authority)
    flagged = {}
    def discover():
        if (GATES / "qualification-failed").is_file() and role != "outside":
            return "", dict(admitted=False, flagged=True, reason="qualification-controller-failed")
        ids = command("/usr/bin/squeue", "--noheader", "--user", account().pw_name, "--name", f"{LABEL}-{role}",
                      "--states", "RUNNING", "--format=%i").split()
        if len(ids) > 1:
            raise ValueError("multiple eligible qualification jobs")
        for job in ids:
            raw = command("/usr/bin/scontrol", "--oneliner", "show", "job", job)
            row = parse_snapshot(raw)
            if role in {"second", "third"}:
                row = trusted_pending(authority, row)
            if (row["job"], row["uid"], row["name"], row["command"], row["workdir"]) != (
                    job, account().pw_uid, f"{LABEL}-{role}", str(SPOOL / f"{role}.sbatch"), str(SPOOL)):
                raise ValueError("qualification scheduler identity differs")
            if f"NodeList={host}" not in raw.split():
                raise ValueError("qualification allocation differs")
            verdict = authorizer.examine(row)
            if verdict["admitted"]:
                return job, verdict
            flagged[job] = verdict
            if role == "outside":
                return job, verdict
        return None

    job, verdict = wait_for(discover, seconds=430)
    if not job:
        return dict(role=role, decision=verdict, flagged_submissions=flagged)
    if role == "outside":
        if verdict["admitted"]:
            raise ValueError("outside submission was admitted")
        return dict(role=role, job=job, decision=verdict)
    ready = GATES / job
    supervisor.ready_directory(ready)
    report = capture_worker_job(ROOT, job, lambda _: write_new(ready / host, (job + "\n").encode(), 0o444),
                                authority=authority, admission=verdict)
    if report["terminal"]["capture_lifecycle_complete"]:
        supervisor.replay(ROOT, report)
    return dict(report, role=role, decision=verdict)


if __name__ == "__main__":
    if re.fullmatch(r"isc-transit-f[0-9]{2}", SPOOL.name) is None:
        raise ValueError("unapproved qualification workspace")
    if sys.argv[1:] == ["controller"]:
        controller()
    elif sys.argv[1:] == ["outside"]:
        deadline = time.monotonic() + 100
        while not (SPOOL / "ready").exists():
            if time.monotonic() >= deadline:
                raise TimeoutError("the outside control did not reach its submission gate")
            time.sleep(.2)
        print(submit("outside"))
    elif sys.argv[1:] and sys.argv[1] in {"second", "third"}:
        continuation(sys.argv[1])
    else:
        if os.geteuid() != 0:
            raise ValueError("qualification operator must be root")
        print(json.dumps(operator(), sort_keys=True))
