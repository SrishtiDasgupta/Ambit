"""One E2b arm on White Lion. The scientific job and F2 sensor bytes stay pinned."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import signal
import subprocess
from statistics import median
import sys
import time

ROOT = Path(__file__).resolve().parent
LOGIN = "white-lion-login"
PACKAGE = Path("/nfshome/user_srishti/ambit-stage-e2-c03")
SERIES = PACKAGE.with_name("ambit-stage-e2-c03-runs")
RESERVATION = "ambit-e2-20261205"
E3_RESERVATION = "ambit-e3-20261209"
HOSTS = {"noaa": (1, 2, 3, 4), "lammps": (1, 2, 4, 5), "gr4j": (1,)}
WORKER_KERNEL = "5.15.0-208-generic"
LOGIN_KERNEL = "5.15.0-203-generic"
SLURM_PIN = "3ad31389eaef34c5837ab73c62a0b59ebd024ecfda0beaa64986607fda99e1a2"
WORKER_HOOK_PIN = "6cac59e299702ed2a066857f4d46831acd42da29eda53a93a9d8f474245e9b91"
F2 = "ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab"
sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]

import isc_scope_e1_live as scope
import isc_scope_s1_live as supervisor
from isc_e2b_gate import publish_gate, submission_plan, timer_source
from isc_e2b_fingerprint import read_packages
from isc_e2b_counters import Counters, packets
from isc_e2_site_sources import recount
from isc_e2b_stats import band_label
from session import replace_stack, write_new
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_transitive_scope import ArchiveAdmission
from src.ambit.slurm_observer_deployment import read_active_stack
from src.ambit.slurm_observer_release import stage_release, verify_release


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def document(path: Path) -> dict:
    return json.loads(path.read_bytes())


def validate(spec: dict) -> tuple[str, tuple[str, ...]]:
    slot = spec["slot"]
    require(re.fullmatch(r"(pilot|arm)-b208-[a-z0-9-]{1,21}", slot) is not None, "invalid arm slot")
    require(type(spec["units"]) is int and spec["units"] > 0, "invalid work")
    if slot.split("-", 3)[2] in ("e3a", "e3b"):
        nodes = tuple(spec.get("e3_nodes", ()))
        eligible = {f"white-lion-node{i}" for i in range(1, 9)}
        shape = (len(nodes), spec.get("ranks_per_node"))
        route_ok = (spec["route"] == "open-rate" and shape in {(1, 1), (2, 1), (4, 1), (8, 1)}
                    if slot.split("-", 3)[2] == "e3b" else
                    spec["route"] == "noaa" and shape in {(1, 8), (2, 8), (4, 8), (8, 8), (8, 1)})
        require(route_ok and spec["mode"] in ("off", "default")
                and len(nodes) == len(set(nodes)) and set(nodes) <= eligible, "invalid E3 allocation")
        return slot, (LOGIN, *nodes)
    if slot.split("-", 3)[2] == "t6":
        require(spec["route"] == "noaa" and spec.get("t6_node") == "white-lion-node2"
                and spec["mode"] in ("off", "default", "default-minus-dns"), "invalid T6 assignment")
        return slot, (LOGIN, spec["t6_node"])
    require("t6_node" not in spec and spec["mode"] in ("off", "default", "full"), "invalid arm profile")
    return slot, (LOGIN, *(f"white-lion-node{i}" for i in HOSTS[spec["route"]]))


def paths(slot: str, route: str) -> tuple[Path, Path, Path]:
    phase = slot.split("-", 3)[2]
    series = {"e3a": SERIES.with_name("ambit-stage-e2-e30-runs"),
              "e3b": SERIES.with_name("ambit-stage-e3b-runs")}.get(phase, SERIES)
    case = series / slot
    return case, case / ("route/work" if route == "noaa" else "work"), Path("/nfshome/ambit-isc-admission") / slot


def workload(spec: dict) -> None:
    require(os.geteuid() != 0 and os.uname().nodename == LOGIN, "wrong workload identity")
    slot, hosts = validate(spec)
    case, _, gates = paths(slot, spec["route"])
    if spec["route"] == "open-rate":
        from isc_e3_open_site import workload as open_rate_workload
        open_rate_workload(spec, ROOT, case, gates, hosts, E3_RESERVATION)
        return
    node = spec.get("t6_node", "")
    scaling = spec.get("e3_nodes")
    package = (PACKAGE.with_name("ambit-stage-e2-e30") if scaling else
               PACKAGE.with_name("ambit-stage-e2-d31") if node else PACKAGE)
    raw = (package / "members.sha256").read_bytes()
    require(hashlib.sha256(raw).hexdigest() == spec["package_manifest_sha256"], "science package manifest changed")
    for name, digest in json.loads(raw).items():
        require(scope.digest(package / name) == digest, f"science package member changed: {name}")
    sys.path.insert(0, str(package))
    measure = runpy.run_path(str(package / "isc_e2_site_job.py"))["measure"]

    class ScopedSubmission:
        def __getattr__(self, name):
            return getattr(subprocess, name)

        def run(self, argv, **kwargs):
            if argv[0] != "/usr/bin/sbatch":
                return subprocess.run(argv, **kwargs)
            script = case / "work.sbatch"
            require(argv[-1] == str(script), "submission wrapper received an unexpected batch script")
            submitted, directives = submission_plan(argv[1:-1], str(script), scoped=True)
            shebang, body = script.read_text().split("\n", 1)
            require(shebang == "#!/bin/bash", "frozen batch script shebang changed")
            script.write_text(shebang + "\n" + directives + body)
            with (case / "e2b-submit.json").open("x") as stream:
                json.dump(dict(original_argv=argv, submitted_argv=submitted,
                               script_sha256=scope.digest(script)), stream, sort_keys=True)
            return subprocess.run(submitted, **kwargs)

    measure.__globals__.update(TIMER=timer_source(gates, hosts), subprocess=ScopedSubmission())
    if scaling:
        ordinary = measure(package, case.parent, slot, spec["route"], spec["units"], E3_RESERVATION,
                           noaa_shape=(tuple(scaling), spec["ranks_per_node"]))
    elif node:
        ordinary = measure(package, SERIES, slot, spec["route"], spec["units"], "ambit-e2-d3-20261206", node)
    else:
        ordinary = measure(package, SERIES, slot, spec["route"], spec["units"], RESERVATION)
    if ordinary.get("science", {}).get("passed"):
        extract = runpy.run_path(str(ROOT / "ordinary.py"))["extract"]
        operands = extract(case)
        (case / "e2b-operands.json").write_text(json.dumps(operands, sort_keys=True))
    print(json.dumps(ordinary, sort_keys=True), flush=True)


def live_job(slot: str, hosts: tuple[str, ...], route: str, reservation: str = RESERVATION,
             *, include_configuring: bool = False) -> dict | None:
    acct = pwd.getpwnam("user_srishti")
    states = "CONFIGURING,RUNNING" if include_configuring else "RUNNING"
    ids = scope.command("/usr/bin/squeue", "--noheader", "--user", acct.pw_name,
                        "--name", f"e2-{slot}", "--states", states, "--format=%i").split()
    if not ids:
        return None
    require(len(ids) == 1, "more than one candidate Slurm job")
    raw = scope.command("/usr/bin/scontrol", "--oneliner", "show", "job", ids[0])
    job = parse_snapshot(raw)
    case, work, _ = paths(slot, route)
    require((job["job"], job["host"], job["name"], job["uid"], job["command"], job["workdir"]) ==
            (ids[0], LOGIN, f"e2-{slot}", acct.pw_uid, str(case / "work.sbatch"), str(work)),
            "scheduler and planned workload identity differ")
    node_expr = re.search(r"(?:^| )NodeList=([^ ]+)", raw)
    require(node_expr is not None and
            set(scope.command("/usr/bin/scontrol", "show", "hostnames", node_expr[1]).split()) == set(hosts[1:]),
            "allocated hosts differ from the frozen route")
    require(f"Reservation={reservation}" in raw.split(), "missing measurement reservation")
    return job


def fresh_predecessor(mode: str, label: str, host: str) -> None:
    staged = document(ROOT / "staged.json")
    predecessor = "default" if mode == "default-minus-dns" else mode
    original = scope.BASE / staged["releases"][f"128-shared-{predecessor}"]
    release = verify_release(original)
    require(release["artifacts"] == staged["artifacts"], "the predecessor artifacts changed")
    profile = release["capture_profile"]
    suffix = f"ambit-e2b-{label}-{host}"
    storage = dict(profile["storage"], spool=f"/var/lib/ambit/{suffix}", archive=f"/nfshome/{suffix}")
    selection = "benchmark-attribution-core-v1" if mode == "default-minus-dns" else profile["source_selection"]
    fresh = stage_release(original, scope.BASE, release["artifacts"], storage_policy=storage,
                          filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                          recording_policy=profile["recording_policy"], maximum_seconds=profile["maximum_seconds"],
                          unix_socket_path_context=profile.get("unix_socket_path_context", False),
                          source_selection=selection)
    (ROOT / "staged.json").rename(ROOT / "staged-source.json")
    staged["releases"]["128-shared-default"] = fresh["release_id"]
    write_new(ROOT / "staged.json", json.dumps(staged).encode())


def collector_times(pids: dict) -> dict:
    result = {}
    for name, pid in pids.items():
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        result[name] = dict(pid=pid, start_ticks=int(fields[19]), ticks=int(fields[11]) + int(fields[12]))
    return result


def probe(pids: dict, repeats: int = 1, thresholds: dict | None = None) -> dict:
    cpus = sorted(os.sched_getaffinity(0))
    began = time.time_ns()
    rows = []
    error = None
    try:
        for _ in range(repeats):
            output = subprocess.check_output(
                ["/usr/bin/taskset", "-c", str(cpus[0]), str(ROOT / "workload"), "pipe", "100000", "1000"],
                timeout=15, text=True,
            )
            pipe, = [item for item in map(json.loads, output.splitlines()) if item["operation"] == "pipe_read"]
            require((pipe["iterations"], pipe["warmup"]) == (100000, 1000), "invalid pipe probe")
            rows.append(pipe["median_ns"])
    except (OSError, ValueError, subprocess.SubprocessError) as failure:
        error = str(failure)
    latency = median(rows) if len(rows) == repeats else None
    return dict(median_ns=latency, median_samples_ns=rows, iterations=100000, warmup=1000,
                band=band_label(latency, thresholds) if thresholds else ("unavailable" if not rows else None),
                error=error, cpu=cpus[0], begin_realtime_ns=began, end_realtime_ns=time.time_ns(),
                ticks=[int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]],
                collector_cpu=collector_times(pids), clock_ticks_per_second=os.sysconf("SC_CLK_TCK"),
                cgroup=Path("/proc/self/cgroup").read_text().strip())


def t6_counters(text: str) -> dict:
    for mount in re.split(r"(?=^device )", text, flags=re.MULTILINE):
        heading = re.match(r"device (\S+) mounted on /nfshome with fstype nfs4?\b", mount)
        if heading:
            fields = re.search(r"^\s*bytes:\s+(.*)$", mount, re.MULTILINE)
            require(fields is not None, "no NFS byte counters for /nfshome")
            counters = [int(value) for value in fields[1].split()]
            return dict(source=heading[1], normal_read_bytes=counters[0],
                        direct_read_bytes=counters[2], server_read_bytes=counters[4])
    raise ValueError("no NFS mountstats entry for /nfshome")


class Window:
    def __init__(self, work: Path, gates: Path, host: str, repeats: int, thresholds: dict | None, *,
                 t6: bool = False, e3: bool = False) -> None:
        self.work, self.gates, self.host = work, gates, host
        self.job = None
        self.repeats, self.thresholds = repeats, thresholds
        self.pids = {}
        self.before = self.after = None
        self.counters = self.counter_result = None
        self.next_check_ns = 0
        self.t6 = t6
        self.e3 = e3
        self.cgroup_first_seen_boot_ns = None
        self.admission_verified_boot_ns = None
        self.collectors_ready_boot_ns = None

    def counters_snapshot(self) -> dict:
        if not (self.t6 or self.e3):
            return {}
        return dict(counters_monotonic_ns=time.monotonic_ns(), packets=packets(),
                    nfs=t6_counters(Path("/proc/self/mountstats").read_text()) if self.t6 and self.host != LOGIN else None)

    def begin(self, job: str, binding: dict) -> None:
        def before_gate():
            path = self.work / "gate-before.json"
            if path.is_file():
                opened = document(path)
                require(opened["job"] == job, "pre-workload gate belongs to another job")
                return opened
            return None

        opened = scope.wait_for(before_gate, seconds=35)
        if self.e3:
            self.collectors_ready_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        self.job = job
        self.pids = binding.get("collector_pids", {})
        self.before = probe(self.pids, self.repeats, self.thresholds)
        self.before.update(self.counters_snapshot())
        self.before["gate"] = opened
        if self.counters is not None:
            self.counters.start()
        publish_gate(self.gates / f"before-{self.host}", job)

    def poll(self) -> None:
        if self.job is None or self.after is not None:
            return
        # Keep external gate reads at 1 Hz under both observer conditions.
        now = time.monotonic_ns()
        if now < self.next_check_ns:
            return
        self.next_check_ns = (now // 1_000_000_000 + 1) * 1_000_000_000
        try:
            science = document(self.work / "scientific-timing.json")
            opened = document(self.work / "gate-after.json")
        except (FileNotFoundError, json.JSONDecodeError):
            return
        require(science["job"] == opened["job"] == self.job, "workload end belongs to a different job")
        if self.counters is not None:
            self.counter_result = self.counters.finish()
        counters = self.counters_snapshot()
        self.after = probe(self.pids, self.repeats, self.thresholds)
        self.after.update(counters)
        self.after["gate"] = opened
        publish_gate(self.gates / f"after-{self.host}", self.job)

    def result(self) -> dict:
        result = dict(job=self.job, before=self.before, after=self.after, counter_diagnostic=self.counter_result)
        if self.e3:
            result.update(cgroup_first_seen_boottime_ns=self.cgroup_first_seen_boot_ns,
                          admission_verified_boottime_ns=self.admission_verified_boot_ns,
                          collectors_ready_boottime_ns=self.collectors_ready_boot_ns)
        return result


def worker_capture(job: dict, admission: dict, authority: Path, window: Window) -> dict:
    release = scope.scoped_release(ROOT, scope.cgroup_scope(ROOT, "slurm-job", job["job"]))
    target = Path(release["capture_profile"]["capture_cgroup"])
    require((target / "step_extern").is_dir(), "Contain did not establish the early extern cgroup")
    owner = (128, 128)
    old = read_active_stack(scope.STACK, service_directory_owner=owner)
    require(hashlib.sha256(old).hexdigest() == WORKER_HOOK_PIN, "unexpected worker idle hook")
    idle_dir = scope.BASE / F2
    new_artifacts = release["artifacts"]
    require(all(scope.digest(idle_dir / name) == new_artifacts[name] for name in ("observer.so", "runtime.pyz")),
            "idle hook artifact pin changed")
    scope.OWNER.mkdir(mode=0o700, exist_ok=True)
    require(not (scope.OWNER / "s").exists(), "observer endpoint is already in use")
    owner_file = scope.OWNER / "owner.json"
    write_new(owner_file, json.dumps({"session_id": ROOT.name}).encode())
    candidate = release["plugstack"].encode()
    runtime = str(scope.BASE / release["release_id"] / "runtime.pyz")
    bootstrap = "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('src.ambit.slurm_observer_service',run_name='__main__')"
    receiver = None
    selected = False
    try:
        with (ROOT / "notices.log").open("xb") as log:
            receiver = subprocess.Popen([sys.executable, "-I", "-S", "-c", bootstrap, runtime,
                "--socket", str(scope.OWNER / "s"), "--output", str(ROOT / "notices"),
                "--maximum-seconds", "1800", "--observed-job-id", job["job"]], stdout=log, stderr=subprocess.STDOUT)
        scope.wait_for(lambda: True if (scope.OWNER / "s").is_socket() else None, seconds=10)
        replace_stack(scope.STACK, old, candidate, service_owner=owner)
        selected = True

        def stop() -> bool:
            window.poll()
            return not target.is_dir() or receiver.poll() is not None

        outcome = scope.native_capture(ROOT, release, lambda b: window.begin(job["job"], b), stop,
                                       authority=authority, admission=admission)
    finally:
        try:
            if selected:
                replace_stack(scope.STACK, candidate, old, service_owner=owner)
        finally:
            if receiver is not None and receiver.poll() is None:
                receiver.send_signal(signal.SIGTERM)
                receiver.wait(timeout=10)
            owner_file.unlink()
    outcome.update(stack_restored=read_active_stack(scope.STACK, service_directory_owner=owner) == old,
                   notice_receiver_rc=receiver.returncode)
    if ROOT.name.startswith("pilot-") and not ROOT.name.startswith("pilot-b208-e3b-") and outcome["terminal"]["capture_lifecycle_complete"]:
        supervisor.replay(ROOT, outcome)
    return outcome


def login_capture(spec: dict, hosts: tuple[str, ...], authority: Path, window: Window) -> dict:
    acct = pwd.getpwnam("user_srishti")
    label = spec["slot"]
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(mode=0o755, exist_ok=True)
    group = None
    process = None
    pids = {}
    limit = time.monotonic() + 1500

    def enter() -> None:
        if group is not None:
            (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(acct.pw_name, acct.pw_gid)
        os.setgid(acct.pw_gid)
        os.setuid(acct.pw_uid)

    def launch(binding: dict) -> None:
        nonlocal process, pids
        pids = binding.get("collector_pids", {})
        with (ROOT / "controller.log").open("xb") as log:
            process = subprocess.Popen([sys.executable, "-I", "-S", str(ROOT / "isc_e2b_site.py"), "workload"],
                       stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, preexec_fn=enter,
                       env=dict(scope.ENV, HOME=acct.pw_dir))

    def stop() -> bool:
        if process is not None and process.poll() is not None:
            return True
        if time.monotonic() > limit:
            raise TimeoutError("E2b controller timed out")
        if window.job is None:
            reservation = (E3_RESERVATION if spec.get("e3_nodes") else
                           "ambit-e2-d3-20261206" if spec.get("t6_node") else RESERVATION)
            job = live_job(label, hosts, spec["route"], reservation)
            if job and all((window.gates / f"before-{host}").is_file() for host in hosts[1:]):
                window.begin(job["job"], {"collector_pids": pids})
        else:
            window.poll()
        return False

    try:
        if spec["mode"] == "off":
            launch({})
            scope.wait_for(lambda: True if stop() else None, seconds=1500)
            result = {}
        else:
            group = parent / label
            group.mkdir()
            release = scope.scoped_release(ROOT, scope.cgroup_scope(ROOT, "controller", label))
            result = scope.native_capture(ROOT, release, launch, stop, authority=authority)
        result["controller_rc"] = process.poll() if process is not None else None
        case, work, _ = paths(label, spec["route"])
        for field, path in (("ordinary", case / "ordinary.json"), ("operands", case / "e2b-operands.json"),
                            ("timer_fences", work / "e2b-gate-timing.json"), ("submitted", case / "e2b-submit.json")):
            if path.is_file():
                result[field] = document(path)
        if label.startswith("pilot-") and result.get("terminal", {}).get("capture_lifecycle_complete"):
            supervisor.replay(ROOT, result)
        return result
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=10)
        if group is not None:
            group.rmdir()


def operator(spec: dict) -> dict:
    label, hosts = validate(spec)
    host = os.uname().nodename
    require(os.geteuid() == 0 and host in hosts, "invalid operator or host")
    require(os.uname().release == (LOGIN_KERNEL if host == LOGIN else WORKER_KERNEL) and
            scope.digest(Path("/etc/slurm/slurm.conf")) == SLURM_PIN, "host platform differs from qualification")
    platform = spec["platform_checks"][host]
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    package_pin = hashlib.sha256(json.dumps(read_packages(), sort_keys=True).encode()).hexdigest()
    require((boot, os.uname().release, scope.digest(Path("/sys/kernel/btf/vmlinux")), package_pin)
            == (platform["boot_id"], platform["kernel"], platform["btf_sha256"], platform["packages_sha256"]),
            "live fingerprint changed")
    _, work, gates = paths(label, spec["route"])
    authority = supervisor.authority_directory(gates)
    repeats = 5 if spec["kind"] == "pilot" and spec["mode"] == "off" else 1
    thresholds = spec.get("bands", {}).get(host)
    window = Window(work, gates, host, repeats, thresholds, t6=bool(spec.get("t6_node")), e3=bool(spec.get("e3_nodes")))
    mode = spec["mode"]
    calibration = probe({})
    if mode != "off":
        fresh_predecessor(mode, label, host)
    if host == LOGIN:
        result = login_capture(spec, hosts, authority, window)
    else:
        authorizer = ArchiveAdmission(authority)
        flagged = {}

        def discover():
            reservation = (E3_RESERVATION if spec.get("e3_nodes") else
                           "ambit-e2-d3-20261206" if spec.get("t6_node") else RESERVATION)
            job = live_job(label, hosts, spec["route"], reservation)
            if job is None:
                return None
            if window.e3 and window.cgroup_first_seen_boot_ns is None:
                cgroup = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope") / f"job_{job['job']}"
                if not cgroup.is_dir():
                    return None
                window.cgroup_first_seen_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            if mode == "off":
                return job, None
            decision = authorizer.examine(job)
            if decision["admitted"]:
                if window.e3:
                    window.admission_verified_boot_ns = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                return job, decision
            flagged[job["job"]] = decision
            return None

        try:
            job, admission = scope.wait_for(discover, seconds=210)
        except TimeoutError as error:
            raise TimeoutError(json.dumps(dict(error="missing F2 admission", flagged=flagged), sort_keys=True)) from error
        if mode == "off":
            if spec["kind"] in ("diagnostic", "counter-pilot"):
                target = Path("/sys/fs/cgroup/system.slice/slurmstepd.scope") / f"job_{job['job']}"
                require((target / "step_extern").is_dir(), "the diagnostic job cgroup is unavailable")
                window.counters = Counters(ROOT, target)
            try:
                window.begin(job["job"], {})

                def done():
                    window.poll()
                    return True if window.after is not None else None

                scope.wait_for(done, seconds=1300)
            finally:
                if window.counters is not None:
                    window.counters.close()
            result = {}
        else:
            result = worker_capture(job, admission, authority, window)
        result.update(scheduler=job, decision=admission)
    return dict(result, **window.result(), host=host, mode=mode, kernel=os.uname().release, boot_id=boot, calibration_probe=calibration)


def review(spec: dict, operands: dict) -> dict:
    slot, hosts = validate(spec)
    host = os.uname().nodename
    require(ROOT.name == slot and host in hosts and spec["mode"] != "off", "invalid review request")
    if spec["route"] == "open-rate":
        from isc_e3_open_site import recount_opens
        source = recount_opens(ROOT, operands, host)
    else:
        source = recount(ROOT, operands, host, spec["mode"])
    terminal = {}
    stderr = {}
    from isc_perf_delivery_sweep import native_tails
    tails = native_tails({"terminal": document(ROOT / "capture" / "terminal.json")})
    for channel in ("process", "success", "filesystem", "network-connect", "network-dns", "network-transfer"):
        directory = ROOT / "capture" / channel
        for name in ("collector-terminal.json", "terminal.json"):
            path = directory / name
            if path.is_file():
                terminal[channel] = document(path)
                break
        if channel not in terminal and channel in tails:
            terminal[channel] = tails[channel]["record"]["payload"]
        output = directory / "collector.stderr"
        if output.is_file():
            stderr[channel] = output.read_text(errors="replace")[-4096:]
    result = dict(source=source, native_terminal=terminal, native_diagnostics=stderr)
    if spec.get("e3_nodes"):
        storage = document(ROOT / "capture" / "terminal.json")["storage"]
        result["archive_ingest"] = archive_ingest(storage)
    return result


def archive_ingest(storage: dict) -> dict:
    """Use published segment and terminal file times as archive-ingest bounds."""
    channels = {}
    for role, receipt in storage["archive_terminal_receipts"].items():
        path = Path(receipt["archive_root"]) / "streams" / receipt["stream_id"]
        terminal_path = path / "terminal.json"
        require(scope.digest(terminal_path) == receipt["terminal_sha256"], "archive terminal differs")
        terminal = document(terminal_path)
        commits = [path / f"{item['ordinal']:020d}" / "commit.json" for item in terminal["segments"]]
        terminal_ns = terminal_path.stat().st_mtime_ns
        first_ns = min((item.stat().st_mtime_ns for item in commits), default=None)
        channels[role] = dict(accepted_bytes=sum(document(item)["bytes"] for item in commits),
                              first_commit_mtime_ns=first_ns, terminal_mtime_ns=terminal_ns,
                              commit_to_terminal_seconds=(terminal_ns - first_ns) / 1e9 if first_ns is not None else None,
                              storage_pressure=storage["streams"][role].get("storage_pressure"))
    return channels


if __name__ == "__main__":
    spec = document(ROOT / "arm.json")
    if sys.argv[1:] == ["workload"]:
        workload(spec)
    elif sys.argv[1:] == ["review"]:
        print(json.dumps(review(spec, json.load(sys.stdin)), sort_keys=True))
    else:
        print(json.dumps(operator(spec), sort_keys=True))
