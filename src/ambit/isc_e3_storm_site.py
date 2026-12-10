"""White Lion E3c submission load, F2 origin capture and live admission."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import shlex
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
LOGIN = "white-lion-login"
ORIGIN = "white-lion-node6"
PAYLOAD = "white-lion-node7"
RESERVATION = "ambit-e3-20261209"
USER = "user_srishti"
TERMINAL = {"BOOT_FAIL", "CANCELLED", "COMPLETED", "DEADLINE", "FAILED", "NODE_FAIL",
            "OUT_OF_MEMORY", "PREEMPTED", "REVOKED", "TIMEOUT"}


def boot_ns() -> int:
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def save(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".partial")
    with temporary.open("x") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")
        os.fchmod(stream.fileno(), 0o444)
    temporary.rename(path)


def wait_for(predicate, seconds: int):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value is not None:
            return value
        time.sleep(0.1)
    raise TimeoutError("E3c condition did not become ready")


def wait_file(path: Path, seconds: int) -> dict:
    return wait_for(lambda: read(path) if path.is_file() else None, seconds)


def submit_argv(work: Path, name: str) -> list[str]:
    return ["/usr/bin/sbatch", "--parsable", f"--job-name={name}", f"--chdir={work}", str(work / (name + ".sbatch"))]


def run_sbatch(work: Path, name: str) -> dict:
    command = submit_argv(work, name)
    started = boot_ns()
    try:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as process:
            spawned = boot_ns()
            try:
                reply, stderr = process.communicate(timeout=45)
            except subprocess.TimeoutExpired:
                process.kill()
                reply, stderr = process.communicate()
                stderr += " [submission exceeded 45 seconds]"
        match = re.fullmatch(r"([1-9][0-9]*)(?:;[^;\s]+)?\n", reply)
        return dict(name=name, host=socket.gethostname(), argv=command, pid=process.pid, start_ns=started,
                    spawned_ns=spawned, end_ns=boot_ns(), rc=process.returncode, stdout=reply, stderr=stderr,
                    job=match[1] if match and process.returncode == 0 else None)
    except OSError as error:
        return dict(name=name, host=socket.gethostname(), argv=command, start_ns=started, end_ns=boot_ns(),
                    error=str(error), job=None)


def names(label: str, origin: str, half: int) -> list[str]:
    return [f"{label}-{origin}{number:02d}" for number in range(1, half + 1)]


def wave(work: Path, label: str, origin: str, half: int, release) -> dict:
    ready = threading.Barrier(half + 1, timeout=30)
    fire = threading.Event()

    def launch(name):
        ready.wait()
        if not fire.wait(120):
            raise TimeoutError("submission release did not arrive")
        return run_sbatch(work, name)

    with ThreadPoolExecutor(max_workers=half) as workers:
        submitted = [workers.submit(launch, name) for name in names(label, origin, half)]
        ready.wait()
        proof = release(fire)
        rows = [future.result() for future in submitted]
    return dict(release=proof, launches=rows)


def controller(work: Path, gates: Path, label: str, half: int) -> None:
    helper = ["/usr/bin/python3.10", "-I", "-S", "-B", str(work / "storm.py")]
    parent_name = label + "-parent"
    parent = work / (parent_name + ".sbatch")
    gate_command = shlex.join([*helper, "gate", str(work), str(gates), label, str(half)])
    parent.write_text("#!/bin/bash\n" + directives(work, ORIGIN, "03:30", parent_name, hold=False)
                      + "set -eu\nexec " + gate_command + "\n")
    inventory = {}
    for origin in ("login", "worker"):
        for name in names(label, origin, half):
            script = work / (name + ".sbatch")
            script.write_text("#!/bin/bash\n" + directives(work, PAYLOAD, "01:00", name, hold=True) + "exec /bin/true\n")
            inventory[name] = dict(origin=origin, argv=submit_argv(work, name),
                                   script_sha256=hashlib.sha256(script.read_bytes()).hexdigest())
    save(work / "intent.json", inventory)
    submitted = run_sbatch(work, parent_name)
    save(work / "parent.json", submitted)
    if not submitted["job"]:
        raise ValueError("the worker-origin admission parent was not accepted")

    def release(fire):
        marker = wait_file(work / "worker-ready.json", 105)
        if marker["parent"] != submitted["job"] or marker["host"] != ORIGIN:
            raise ValueError("worker rendezvous does not match the admitted parent")
        with socket.create_connection((ORIGIN, marker["port"]), timeout=8) as peer:
            peer.settimeout(8)
            begin = boot_ns()
            peer.sendall((marker["token"] + "\n").encode())
            with peer.makefile("rb") as stream:
                remote = int(stream.readline(32))
            end = boot_ns()
            fire.set()
        return dict(send_ns=begin, remote_release_ns=remote, receive_ns=end)

    save(work / "login-wave.json", wave(work, label, "login", half, release))
    wait_file(gates / "finish.json", 100)


def directives(work: Path, host: str, duration: str, name: str, *, hold: bool) -> str:
    fields = [f"--reservation={RESERVATION}", f"--nodelist={host}", "--nodes=1", "--ntasks=1",
              "--cpus-per-task=1", "--mem=256M", f"--time=00:{duration}", "--export=NIL",
              f"--output={work}/{name}-%j.out", f"--error={work}/{name}-%j.err"]
    if hold:
        fields.append("--hold")
    return "".join("#SBATCH " + shlex.quote(word) + "\n" for word in fields)


def worker(work: Path, gates: Path, label: str, half: int) -> None:
    parent = os.environ["SLURM_JOB_ID"]
    if socket.gethostname() != ORIGIN or os.environ.get("SLURM_PROCID") != "0":
        raise ValueError("worker submission origin is not the expected rank")

    def release(fire):
        with socket.create_server(("", 0)) as listener:
            listener.settimeout(30)
            token = secrets.token_hex(16)
            save(work / "worker-ready.json", dict(host=ORIGIN, parent=parent, rank=0,
                                                  port=listener.getsockname()[1], token=token))
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(5)
                with peer.makefile("rb") as stream:
                    if stream.readline(65) != (token + "\n").encode():
                        raise ValueError("invalid submission barrier nonce")
                at = boot_ns()
                peer.sendall(f"{at}\n".encode())
                fire.set()
            return dict(release_ns=at)

    result = wave(work, label, "worker", half, release)
    result.update(parent=parent, rank=0, step=os.environ["SLURM_STEP_ID"])
    save(work / "worker-wave.json", result)
    wait_file(gates / "finish.json", 100)


def worker_gate(work: Path, gates: Path, label: str, half: int) -> None:
    job = os.environ["SLURM_JOB_ID"]
    witness = wait_file(gates / "parent-ready.json", 85)
    if witness["job"] != job:
        raise ValueError("worker gate is for a different parent")
    command = ["/usr/bin/srun", "--nodes=1", "--ntasks=1", "--mpi=none", "--",
               "/usr/bin/python3.10", "-I", "-S", "-B", str(work / "storm.py"), "worker",
               str(work), str(gates), label, str(half)]
    os.execv(command[0], command)


def live_jobs(label: str) -> dict:
    from src.ambit.isc_e1a_binding import parse_snapshot

    lines = subprocess.check_output(["/usr/bin/scontrol", "-o", "show", "job"], text=True, timeout=15)
    jobs = {}
    for line in lines.splitlines():
        if not re.search(r"(?:^| )JobName=" + re.escape(label) + r"-\S+(?: |$)", line):
            continue
        if not re.search(r"(?:^| )JobState=(PENDING|RUNNING|CONFIGURING|COMPLETING)(?: |$)", line):
            continue
        row = parse_snapshot(line)
        if row["uid"] != pwd.getpwnam(USER).pw_uid or f"Reservation={RESERVATION}" not in line.split():
            raise ValueError("storm scheduler candidate has an unexpected owner or reservation")
        if row["job"] in jobs:
            raise ValueError("duplicate live scheduler row")
        jobs[row["job"]] = {"fields": row, "raw": line}
    return jobs


def assess_live(work: Path, gates: Path, label: str, half: int, authority: Path) -> dict:
    from src.ambit.isc_transitive_scope import ArchiveAdmission

    authorizer = ArchiveAdmission(authority)
    attempts, snapshots, decisions, first_seen = {}, {}, {}, {}
    stamp = {}
    intent = wait_file(work / "intent.json", 30)
    started = time.monotonic()
    login = wait_file(work / "login-wave.json", 130)
    worker = wait_file(work / "worker-wave.json", 30)
    if len(login["launches"]) != half or len(worker["launches"]) != half:
        raise ValueError("independent launch inventory differs")
    for item in login["launches"] + worker["launches"]:
        if item["name"] in attempts or item["name"] not in intent:
            raise ValueError("duplicate or unregistered storm launch")
        attempts[item["name"]] = item
    ids = {row["job"] for row in attempts.values() if row["job"] is not None}
    deadline = time.monotonic() + 38
    while time.monotonic() < deadline and ids - decisions.keys():
        live = live_jobs(label)
        now = boot_ns()
        for job in sorted(ids - decisions.keys(), key=int):
            if job not in live:
                continue
            row = live[job]
            snapshots.setdefault(job, row)
            first_seen.setdefault(job, now)
            result = authorizer.examine(row["fields"])
            if result["admitted"]:
                decisions[job] = result
                stamp[job] = dict(first_seen_ns=first_seen[job], admitted_ns=boot_ns())
            elif result["reason"] != "submitter-scope-unproven":
                decisions[job] = result
        if ids - decisions.keys():
            time.sleep(0.2)
    return dict(intent=intent, independent_attempts=attempts, scheduler=snapshots, decisions=decisions,
                admission_observation=stamp, login_release=login["release"], worker_release=worker["release"],
                worker_step=worker["step"], worker_rank=worker["rank"], worker_parent=worker["parent"],
                adjudication_duration_seconds=time.monotonic() - started)


def verify_platform(root: Path, host: str) -> None:
    from isc_e2b_fingerprint import read_packages
    from isc_e2b_site import SLURM_PIN
    from isc_scope_e1_live import digest

    pin = read(root / "item.json")["platform"][host]
    current = (os.uname().release, Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
               digest(Path("/sys/kernel/btf/vmlinux")), digest(Path("/etc/slurm/slurm.conf")),
               hashlib.sha256(json.dumps(read_packages(), sort_keys=True).encode()).hexdigest())
    if current != (pin["kernel"], pin["boot_id"], pin["btf_sha256"], SLURM_PIN, pin["packages_sha256"]):
        raise ValueError("storm host fingerprint differs from E3 qualification")


def login_capture(work: Path, gates: Path, label: str, half: int, authority: Path) -> dict:
    import isc_e2b_site as site
    import isc_scope_e1_live as scope

    account = pwd.getpwnam(USER)
    work.mkdir(mode=0o700, parents=True)
    os.chown(work, account.pw_uid, account.pw_gid)
    (work / "storm.py").write_bytes(Path(__file__).read_bytes())
    (work / "storm.py").chmod(0o444)
    group = Path("/sys/fs/cgroup/ambit-observed") / label
    group.parent.mkdir(mode=0o755, exist_ok=True)
    group.mkdir()
    process = None
    checker = None
    proof = {}
    started = time.monotonic()

    def enter():
        (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(account.pw_name, account.pw_gid)
        os.setgid(account.pw_gid)
        os.setuid(account.pw_uid)

    def verify():
        try:
            proof.update(assess_live(work, gates, label, half, authority))
        except Exception as error:
            proof["error"] = repr(error)
        finally:
            save(gates / "finish.json", {"item": label})

    def begin(_binding):
        nonlocal process, checker
        with (ROOT / "controller.log").open("xb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(work / "storm.py"), "controller",
                                        str(work), str(gates), label, str(half)], stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT, preexec_fn=enter,
                                       env=dict(scope.ENV, HOME=account.pw_dir))
        checker = threading.Thread(target=verify)
        checker.start()

    def done():
        return (process is not None and process.poll() is not None and checker is not None and not checker.is_alive()
                or time.monotonic() - started > 200)

    try:
        site.fresh_predecessor("default", label, LOGIN)
        release = scope.scoped_release(ROOT, scope.cgroup_scope(ROOT, "controller", label))
        outcome = scope.native_capture(ROOT, release, begin, done, authority=authority)
        outcome.update(controller_rc=process.poll() if process else None, adjudication=proof)
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        if checker is not None:
            checker.join(timeout=20)
        group.rmdir()
    outcome["payloads"] = finish_payloads(label, proof)
    return outcome


def finish_payloads(label: str, proof: dict) -> dict:
    """Release verified payloads only after observing and adjudicating held jobs."""
    live = live_jobs(label)
    sources = {job: data["fields"] for job, data in live.items() if not data["fields"]["name"].endswith("-parent")}
    declared = {row["job"]: row for row in proof.get("independent_attempts", {}).values() if row["job"]}
    valid = []
    rejected = []
    for job, row in sources.items():
        witness = declared.get(job)
        decision = proof.get("decisions", {}).get(job, {})
        expected_chain = ([proof.get("worker_parent"), job] if witness and witness["host"] == ORIGIN else [job])
        if (witness and witness["name"] == row["name"] and row["state"] == "PENDING"
                and decision.get("admitted") and decision.get("chain") == expected_chain
                and decision.get("binding", {}).get("native_pid") == witness.get("pid")):
            valid.append(job)
        else:
            rejected.append(job)
    if rejected:
        subprocess.run(["/usr/bin/scancel", *rejected], check=True, timeout=15)
    if valid:
        subprocess.run(["/usr/bin/scontrol", "release", ",".join(valid)], check=True, timeout=25)
    ids = valid + rejected
    rows = []
    terminal_complete = not ids
    if ids:
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            raw = subprocess.check_output(["/usr/bin/sacct", "-nP", "-j", ",".join(ids),
                                           "-o", "JobIDRaw,State,ExitCode,NTasks,NodeList"], text=True, timeout=15)
            rows = [line.split("|") for line in raw.splitlines()]
            if {r[0] for r in rows if r[1].split()[0] in TERMINAL} >= set(ids):
                terminal_complete = True
                break
            time.sleep(1)
    return dict(released=valid, cancelled=rejected, accounting=rows, terminal_complete=terminal_complete)


def origin_capture(work: Path, gates: Path, label: str, authority: Path) -> dict:
    import isc_e2b_site as site
    import isc_scope_e1_live as scope
    from src.ambit.isc_transitive_scope import ArchiveAdmission

    authorizer = ArchiveAdmission(authority)

    def discover():
        for job, witness in live_jobs(label).items():
            row = witness["fields"]
            if row["name"] != label + "-parent" or row["state"] != "RUNNING":
                continue
            if (row["host"], row["command"], row["workdir"]) != (
                    LOGIN, str(work / (label + "-parent.sbatch")), str(work)):
                raise ValueError("unexpected worker-origin parent")
            if "NodeList=" + ORIGIN not in witness["raw"].split():
                raise ValueError("worker-origin parent has unexpected placement")
            decision = authorizer.examine(row)
            if decision["admitted"]:
                return row, decision
        return None

    class Ready:
        def begin(self, job: str, _binding: dict) -> None:
            save(gates / "parent-ready.json", {"job": job, "host": ORIGIN})

        def poll(self) -> None:
            pass

    row, verdict = wait_for(discover, 135)
    site.fresh_predecessor("default", label, ORIGIN)
    outcome = site.worker_capture(row, verdict, authority, Ready())
    return dict(outcome, scheduler_parent=row, admission_parent=verdict)


def operator() -> None:
    sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]
    import isc_scope_e1_live as scope
    import isc_scope_s1_live as supervisor

    spec = read(ROOT / "item.json")
    label = spec["label"]
    host = socket.gethostname()
    if (os.geteuid() != 0 or host not in (LOGIN, ORIGIN) or ROOT.name != label
            or not re.fullmatch(r"isc-e3c-[0-9]+-[0-9]+(?:-q[0-9]+)?", label)):
        raise ValueError("unexpected E3c operator context")
    verify_platform(ROOT, host)
    work = Path("/nfshome/user_srishti/ambit-e3c") / label
    gates = Path("/nfshome/ambit-isc-admission") / label
    authority = supervisor.authority_directory(gates)
    if host == LOGIN:
        result = login_capture(work, gates, label, spec["concurrency"] // 2, authority)
    else:
        result = origin_capture(work, gates, label, authority)
    try:
        scope.archive(ROOT, result, "success")
        scope.archive(ROOT, result, "process")
    except (OSError, ValueError, KeyError) as error:
        result["archive_export_error"] = repr(error)
    print(json.dumps(dict(result, host=host), sort_keys=True))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        operator()
    else:
        mode, work_arg, gates_arg, label_arg, half_arg = sys.argv[1:]
        commands = {"controller": controller, "worker": worker, "gate": worker_gate}
        commands[mode](Path(work_arg), Path(gates_arg), label_arg, int(half_arg))
