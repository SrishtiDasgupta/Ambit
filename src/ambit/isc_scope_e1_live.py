"""Run the fixed E1 submission controls with isolated login and parent scopes."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import subprocess
import sys
import time

RUN = "ambit-worker-profiles-isc-e1-scoped-01"
JOB_NAME = "isc-e1a-parent"
SPOOL = Path("/nfshome/user_srishti") / RUN
BASE = Path("/opt/ambit/slurm-observer")
OWNER = Path("/run/ambit-slurm-observer")
STACK = Path("/etc/slurm/plugstack.conf")
ENV = dict(PATH="/usr/bin:/bin", LC_ALL="C", TZ="UTC")


def control_source(original: str) -> str:
    """Keep the original E1 payload and insert a wait in the existing batch shell."""
    run = 'RUN = "ambit-worker-profiles-isc-e1a"'
    script = r'parent.write_text("#!/bin/bash\nset -euo pipefail\nexec " + shlex.join(['
    gate = (
        f"root=/var/tmp/{RUN}\n"
        "for ((i=0;i<240;i++)); do\n"
        '  if [[ -r "$root/go" ]] && [[ $(<"$root/go") == "$SLURM_JOB_ID" ]]; then break; fi\n'
        "  sleep .5\n"
        "done\n"
        '[[ -r "$root/go" ]] && [[ $(<"$root/go") == "$SLURM_JOB_ID" ]] || exit 70\n'
    )
    if original.count(run) != 1 or original.count(script) != 1:
        raise ValueError("the fixed E1 controller no longer has the reviewed entry points")
    prefix = "#!/bin/bash\nset -euo pipefail\n" + gate + "exec "
    return original.replace(run, f"RUN = {RUN!r}").replace(script, f"parent.write_text({prefix!r} + shlex.join([")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def wait_for(get, *, seconds: float):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = get()
        if value is not None:
            return value
        time.sleep(.15)
    raise TimeoutError("E1 admission did not finish in its diagnostic window")


def command(*args: str) -> str:
    return subprocess.check_output(args, timeout=12, text=True, env=ENV)


def continuation_evidence(parent: str, scheduler: dict) -> dict:
    """Get Slurm's stored submission script and independently verify parent termination."""
    from tempfile import TemporaryDirectory

    evidence = dict(parent=parent, parent_completed=False)
    if not parent.isascii() or not parent.isdecimal() or not scheduler["job"].isascii() or not scheduler["job"].isdecimal():
        raise ValueError("invalid scheduler job identity")
    script = Path(scheduler["command"])
    with TemporaryDirectory(prefix="ambit-submission-script-") as directory:
        submitted = Path(directory) / "batch"
        try:
            subprocess.run(["/usr/bin/scontrol", "write", "batch_script", scheduler["job"], str(submitted)],
                           check=True, capture_output=True, timeout=12, env=ENV)
            evidence["submitted_script_sha256"] = digest(submitted)
        except (OSError, subprocess.SubprocessError) as error:
            evidence["script_read_error"] = str(error)
    try:
        fd = os.open(script, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as source:
            before = os.fstat(source.fileno())
            raw = source.read(1024 * 1024 + 1)
            after = os.fstat(source.fileno())
        if ((before.st_dev, before.st_ino, before.st_size, before.st_ctime_ns) ==
                (after.st_dev, after.st_ino, after.st_size, after.st_ctime_ns)
                and before.st_uid == scheduler["uid"] and len(raw) == before.st_size <= 1024 * 1024):
            evidence["expected_script_sha256"] = hashlib.sha256(raw).hexdigest()
    except OSError as error:
        evidence["script_read_error"] = str(error)
    if scheduler["dependency"] is None:
        try:
            lines = command("/usr/bin/sacct", "--noheader", "--parsable2", "-j", parent,
                            "-o", "JobIDRaw,State,ExitCode").splitlines()
            terminal = [line for line in lines if line.split("|", 1)[0] == parent]
            evidence["parent_completed"] = terminal == [f"{parent}|COMPLETED|0:0"]
            evidence["parent_accounting"] = terminal
        except subprocess.SubprocessError as error:
            evidence["parent_read_error"] = str(error)
    return evidence


def scoped_release(root: Path, scope: dict) -> dict:
    from src.ambit.slurm_observer_release import ARTIFACTS, stage_release, verify_release

    stage = read(root / "staged.json")
    source = BASE / stage["releases"]["128-shared-default"]
    precedent = verify_release(source)
    if precedent["artifacts"] != stage["artifacts"]:
        raise ValueError("the E2 predecessor differs")
    if scope["kind"] == "slurm-job" and "fixed_observer" in stage:
        # Only the scope and SPANK job filter vary per allocation. Run the
        # verified trial release's collectors and receiver from their original paths.
        from src.ambit.slurm_observer_deployment import optional_stack
        from src.ambit.observed_cgroup_scope import scope_path
        from src.ambit.slurm_observer_capture import decode_capture_profile
        pin = precedent["artifacts"]["observer.so"]
        plugin = BASE / pin / "observer.so"
        if str(plugin) != stage["fixed_observer"] or digest(plugin) != pin:
            raise ValueError("Fixed observer differs from the verified release")
        profile = dict(precedent["capture_profile"], observed_cgroup=scope, capture_cgroup=scope_path(scope))
        from src.ambit.slurm_observer_service import _canonical
        encoded = _canonical(profile)
        decode_capture_profile(encoded)
        return dict(precedent, capture_profile=profile, scope_source_release=precedent["release_id"],
                    scoped_profile_sha256=hashlib.sha256(encoded).hexdigest(),
                    plugstack=optional_stack(plugin, observed_job_id=int(scope["subject"])).decode())
    inputs = root / "incoming"
    inputs.mkdir(mode=0o700)
    pins = dict(precedent["artifacts"])
    for artifact in ARTIFACTS:
        path = root / artifact if artifact in {"observer.so", "runtime.pyz"} else source / artifact
        if artifact in {"observer.so", "runtime.pyz"}:
            pins[artifact] = read(root / "pins.json")[artifact]
        if digest(path) != pins[artifact]:
            raise ValueError(f"{artifact} differs from its release pin")
        shutil.copy2(path, inputs / artifact)
    profile = precedent["capture_profile"]
    return stage_release(inputs, BASE, pins, storage_policy=profile["storage"],
                         filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                         recording_policy=profile["recording_policy"],
                         maximum_seconds=profile["maximum_seconds"],
                         unix_socket_path_context=profile.get("unix_socket_path_context", False),
                         source_selection=profile["source_selection"], observed_cgroup=scope,
                         **({"nfs_handle_mount": profile["nfs-open-handles-v1"]} if "nfs-open-handles-v1" in profile else {}))


def cgroup_scope(root: Path, kind: str, subject: str) -> dict:
    from src.ambit.observed_cgroup_scope import scope_path

    host = os.uname().nodename
    stage = read(root / "staged.json")
    probe = BASE / stage["releases"]["128-shared-default"] / "cgroup_probe"
    if digest(probe) != stage["artifacts"]["cgroup_probe"]:
        raise ValueError("cgroup identity probe differs")
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    scope = dict(kind=kind, subject=subject, host=host, boot_id=boot_id, cgroup_id=1)
    reply = command(str(probe), "--cgroup", scope_path(scope))
    match = re.fullmatch(r"ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n", reply)
    if not match:
        raise ValueError("unexpected cgroup ID response")
    scope["cgroup_id"] = int(match[1])
    return scope


def native_capture(root: Path, release: dict, on_ready, stop, *, authority: Path | None = None, admission: dict | None = None) -> dict:
    from src.ambit import slurm_observer_capture as capture
    from isc_poll100 import wrap, witness

    profile = release["capture_profile"]
    adapter = root / "poll100.so"
    if digest(adapter) != read(root / "cadence.json")["dns_adapter_sha256"]:
        raise ValueError("the 100 ms DNS adapter differs")
    os.sched_setaffinity(0, profile["recording_policy"]["cpu_affinity"])
    observed = {}

    def ready(binding):
        pids = binding["collector_pids"]
        observed.update(witness({name: {"pid": pid} for name, pid in pids.items()}, adapter=adapter))
        for pid in pids.values():
            for task in Path(f"/proc/{pid}/task").iterdir():
                os.setpriority(os.PRIO_PROCESS, int(task.name), -5)
        if authority is not None:
            from src.ambit.isc_transitive_scope import publish_scope
            publish_scope(authority, root / "capture", release, admission)
        on_ready(binding)

    original = wrap(capture, profile, adapter=adapter)
    try:
        terminal = capture.run_passive_node_capture(profile, root / "capture",
                    session_id=root.name, on_ready=ready, stop_requested=stop)
    finally:
        capture.subprocess.Popen = original
    return dict(release=release, terminal=terminal, cadence=observed)


def archive(root: Path, report: dict, role: str) -> None:
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records

    receipt = report["terminal"]["storage"]["archive_terminal_receipts"][role]
    store = FilesystemArchive(Path(receipt["archive_root"]), create=False)
    with (root / (role + ".jsonl")).open("xb") as file:
        for record in iter_archive_records(store, receipt["stream_id"],
                                          expected_terminal_sha256=receipt["terminal_sha256"]):
            file.write(record.rstrip(b"\n") + b"\n")


def login(root: Path) -> dict:
    acct = pwd.getpwnam("user_srishti")
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(mode=0o755, exist_ok=True)
    group = parent / RUN
    group.mkdir()
    process = None

    def enter():
        (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(acct.pw_name, acct.pw_gid)
        os.setgid(acct.pw_gid)
        os.setuid(acct.pw_uid)

    def ready(_binding):
        nonlocal process
        control = root / "control.py"
        if digest(control) != read(root / "pins.json")["control.py"]:
            raise ValueError("the fixed E1 controller differs")
        with control.open("rb") as source, (root / "controller.log").open("xb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(control), "controller", str(SPOOL)],
                stdin=source, stdout=log, stderr=subprocess.STDOUT, preexec_fn=enter,
                env=dict(ENV, HOME=acct.pw_dir))

    started = time.monotonic()
    try:
        release = scoped_release(root, cgroup_scope(root, "controller", RUN))
        report = native_capture(root, release, ready,
                                lambda: (process is not None and process.poll() is not None)
                                        or time.monotonic() - started > 320)
        report["controller_rc"] = process.poll() if process else None
        if (SPOOL / "controller-result.json").exists():
            report["controller"] = read(SPOOL / "controller-result.json")
        archive(root, report, "success")
        return report
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        group.rmdir()


def compute(root: Path) -> dict:
    from src.ambit.isc_e1a_binding import parse_snapshot

    acct = pwd.getpwnam("user_srishti")
    def discover():
        output = command("/usr/bin/squeue", "--noheader", "--user", acct.pw_name,
                         "--name", JOB_NAME, "--states", "RUNNING", "--format=%i")
        return output.strip() or None

    job = wait_for(discover, seconds=250)
    if not re.fullmatch(r"[1-9][0-9]{0,9}", job):
        raise ValueError("expected exactly one running E1 parent")
    live = command("/usr/bin/scontrol", "--oneliner", "show", "job", job)
    info = parse_snapshot(live)
    if (info["job"] != job or info["host"] != "white-lion-login" or info["uid"] != acct.pw_uid
            or info["name"] != JOB_NAME or info["command"] != str(SPOOL / "parent.sh")
            or info["workdir"] != str(SPOOL)
            or not re.search(r"(?:^|\s)NodeList=white-lion-node4(?:\s|$)", live)):
        raise ValueError("the parent job allocation differs")
    from session import write_new
    report = capture_worker_job(root, job, lambda _binding: write_new(root / "go", (job + "\n").encode(), 0o444))
    report["live_scheduler"] = info
    for role in ("process", "success"):
        archive(root, report, role)
    return report


def capture_worker_job(root: Path, job: str, on_ready, *, until_retired: bool = False, notice_seconds: int = 240, authority: Path | None = None, admission: dict | None = None) -> dict:
    """Capture a scheduler-admitted job and restore the local passive hook."""
    from session import LEGACY, replace_stack, write_new
    from src.ambit.slurm_observer_deployment import read_active_stack
    from src.ambit.slurm_observer_release import verify_release

    scope = cgroup_scope(root, "slurm-job", job)
    target = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope") / ("job_" + job)
    if not (target / "step_extern").is_dir():
        raise ValueError("parent allocation has no early extern cgroup")
    release = scoped_release(root, scope)

    owner = (128, 128)
    old = read_active_stack(STACK, service_directory_owner=owner)
    match = re.fullmatch(rb"optional /opt/ambit/slurm-observer/([a-f0-9]{64})/observer\.so notice-socket=/run/ambit-slurm-observer/s\n", old)
    legacy = hashlib.sha256(old).hexdigest() == LEGACY
    if not legacy and (not match or verify_release(BASE / match[1].decode())["plugstack"].encode() != old):
        raise ValueError("unexpected predecessor Slurm hook")
    OWNER.mkdir(mode=0o700, exist_ok=True)
    if (OWNER / "owner.json").exists() or (OWNER / "s").exists():
        raise ValueError("another observer owns the notice endpoint")
    write_new(OWNER / "owner.json", json.dumps({"session_id": root.name}).encode())
    candidate = (old if legacy else b"") + release["plugstack"].encode()
    runtime = str(BASE / release["release_id"] / "runtime.pyz")
    bootstrap = "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('src.ambit.slurm_observer_service',run_name='__main__')"
    receiver = None
    switched = False
    try:
        with (root / "notices.log").open("xb") as log:
            receiver = subprocess.Popen([sys.executable, "-I", "-S", "-c", bootstrap, runtime,
                "--socket", str(OWNER / "s"), "--output", str(root / "notices"),
                *([] if until_retired else ["--maximum-seconds", str(notice_seconds)]), "--observed-job-id", job], stdout=log, stderr=subprocess.STDOUT)
        wait_for(lambda: True if (OWNER / "s").is_socket() else None, seconds=10)
        replace_stack(STACK, old, candidate, service_owner=owner)
        switched = True
        report = native_capture(root, release, on_ready,
                               lambda: not target.exists() or (not until_retired and receiver.poll() is not None),
                               authority=authority, admission=admission)
        report["job"] = job
    finally:
        try:
            if switched:
                replace_stack(STACK, candidate, old, service_owner=owner)
        finally:
            if receiver is not None and receiver.poll() is None:
                receiver.send_signal(signal.SIGTERM)
                receiver.wait(timeout=10)
            (OWNER / "owner.json").unlink()

    report["notice_receiver_rc"] = receiver.returncode
    report["stack_restored"] = read_active_stack(STACK, service_directory_owner=owner) == old
    report["predecessor_stack_sha256"] = hashlib.sha256(old).hexdigest()
    return report


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    if os.geteuid() != 0 or root != Path("/var/tmp") / RUN:
        raise SystemExit("the scoped E1 operator directory and root identity are required")
    sys.path[:0] = [str(root / "runtime.pyz"), str(root)]
    host = os.uname().nodename
    if host not in {"white-lion-node4", "white-lion-login"}:
        raise SystemExit("unexpected E1 control host")
    print(json.dumps(login(root) if host == "white-lion-login" else compute(root), sort_keys=True))
