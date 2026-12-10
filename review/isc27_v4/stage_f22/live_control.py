"""Submit only the fixed F2.2 CLI matrix and one no-worker-capture control."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

SBATCH = "/usr/bin/sbatch"
NODES = ("white-lion-node6", "white-lion-node7")
HOLD = {"--hold", "-vH"}
EXPECTED_REJECTION = {
    "unknown future --option=value",
    "unknown future --option value",
    "unknown future bare flag",
}


def command(*argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=15, check=False)


def submit(root, ordinal, spec):
    label = spec["case"]
    name = f"ambit-f22-m{ordinal:02d}"
    work = root / name
    work.mkdir(mode=0o700)
    script = work / "job.sh"
    target = work / "body.json"
    shared = "#!/bin/bash\n"
    if label.startswith("#SBATCH"):
        shared += "".join(entry + "\n" for entry in spec["off_argv_or_scheduler_context"]["script_directives"])
        shared = shared.replace("=trial", "=" + name).replace("=/work", "=" + str(work))
    body = ("/usr/bin/python3.10 -c " + shlex.quote(
        'import json,os,socket,time; print(json.dumps(dict(job=os.environ["SLURM_JOB_ID"], '
        'host=socket.gethostname(),boot=open("/proc/sys/kernel/random/boot_id").read().strip(),'
        'boottime_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME))))') + " > " + shlex.quote(str(target))
        + "\nsleep 4")
    script.write_text(shared + "set -eu\n" + body + "\n")
    args = [token.replace("/work/job.sh", str(script)).replace("/work", str(work)).replace("trial", name)
            for token in spec["argv"][1:]]
    if any(token.startswith("--wrap=") for token in args):
        args = ["--wrap=" + body if token.startswith("--wrap=") else token for token in args]
    elif "--wrap" in args:
        args[args.index("--wrap") + 1] = body
    if "--job-name" not in args and not any(token.startswith("--job-name=") for token in args):
        if label == "environment variable supplies job name":
            env_name = name
        elif label.startswith("#SBATCH supplies name"):
            env_name = None
        else:
            env_name = name
    else:
        env_name = None
    if "-J" in args or any(token.startswith("-J") for token in args):
        env_name = None
    env = dict(os.environ)
    if env_name:
        env["SBATCH_JOB_NAME"] = env_name
    if label == "environment resource setting with explicit argv identity":
        env["SBATCH_NODES"] = "2"
    two = label in {"-N 2", "--nodes=2 and --ntasks=8", "--nodes 2", "#SBATCH resource directive only",
                    "environment resource setting with explicit argv identity"}
    prefix = [SBATCH, "--time=00:01:00", "--mem=128M",
              "--nodelist=" + ",".join(NODES if two else NODES[:1]),
              "--output=" + str(work / "slurm.out"), "--error=" + str(work / "slurm.err")]
    # Matrix labels and values come from the frozen audit. Slurm output determines validity.
    argv = [*prefix, *args]
    begin = time.monotonic()
    proc = subprocess.Popen(argv, cwd=work, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    job = None
    snapshot = None
    released = None
    new_ids = set()
    try:
        until = begin + 30
        while time.monotonic() < until:
            listing = command("/usr/bin/squeue", "--noheader", f"--user={os.getuid()}", f"--name={name}", "--format=%i")
            new_ids.update(value for value in listing.stdout.split() if value.isdecimal())
            if len(new_ids) > 1:
                raise ValueError(f"{name}: more than one live job found")
            if new_ids:
                job, = new_ids
                found = command("/usr/bin/scontrol", "--oneliner", "show", "job", job)
                if found.returncode == 0 and re.search(r"JobState=(PENDING|CONFIGURING|RUNNING|COMPLETING)\b", found.stdout):
                    snapshot = snapshot or found.stdout
                    if released is None and (HOLD & set(args)):
                        released = command("/usr/bin/scontrol", "release", job).returncode
            if proc.poll() is not None and (snapshot or not new_ids):
                if not snapshot and proc.returncode == 0:
                    time.sleep(.15)
                    continue
                break
            time.sleep(.15)
        stdout, stderr = proc.communicate(timeout=40)
        printed = re.fullmatch(r"(?:Submitted batch job )?([1-9][0-9]*)(?:;[^\s;]+)?\n", stdout)
        if printed:
            printed_job = printed[1]
            if job and printed_job != job:
                raise ValueError(f"{name}: job print differs from live allocation")
            job = printed_job
        status = None
        until = time.monotonic() + 40
        while job and time.monotonic() < until:
            response = command("/usr/bin/sacct", "--noheader", "--parsable2", "-j", job, "-o", "JobIDRaw,State,ExitCode")
            status = response.stdout
            if target.is_file() and any(
                line.startswith(job + "|COMPLETED|") for line in status.splitlines()
            ):
                break
            if any(line.startswith(job + "|") and re.search(r"\|(FAILED|CANCELLED|TIMEOUT)", line)
                   for line in status.splitlines()):
                break
            time.sleep(.25)
        return dict(case=label, argv=argv, job=job, stdout=stdout, stderr=stderr,
                    rc=proc.returncode, expected_rejection=label in EXPECTED_REJECTION,
                    live_scheduler=snapshot, released=released,
                    body=json.loads(target.read_bytes()) if target.is_file() else None, accounting=status)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
        if job and not target.exists():
            command("/usr/bin/scancel", job)


if __name__ == "__main__":
    plan = json.load(sys.stdin)
    root = Path(os.environ["HOME"]) / plan["label"]
    root.mkdir(mode=0o700)
    rows = []
    for ordinal, spec in enumerate(plan["cases"], 1):
        try:
            rows.append(submit(root, ordinal, spec))
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            rows.append(dict(case=spec["case"], exception=str(error)))
        (root / "controller-result.json").write_text(json.dumps({"cases": rows}, sort_keys=True))
    print(json.dumps({"cases": rows}, sort_keys=True))
