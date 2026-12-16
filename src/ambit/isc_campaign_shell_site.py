"""White Lion operator support for fixed shell qualification controls."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
HOSTS = tuple(f"white-lion-node{i}" for i in range(1, 5))
ACCOUNT = "user_srishti"
WORK = Path("/nfshome") / ACCOUNT / ROOT.name
AUTHORITY = Path("/nfshome/ambit-isc-admission") / ROOT.name
F23_STATE = Path("/run/ambit-" + ROOT.name.removeprefix("isc-campaign-shell-"))
HERMES_PYTHON = Path("/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python")


def prepare(root: Path) -> dict:
    from isc_f2_restoration_check import CONFIG_PIN, collect, sha
    from isc_scope_e1_live import BASE, OWNER
    from src.ambit.slurm_observer_release import verify_release

    host = os.uname().nodename
    request = json.loads((root / "restoration.json").read_bytes())
    candidate = json.loads((root/"candidate.json").read_bytes())
    gate = candidate.get("version") in {"F2.3", "F2.4"}
    if gate:
        gate_config = json.loads((F23_STATE / "config.json").read_bytes())
        if gate_config.get("watchdog_seconds") != candidate.get("gate_watchdog_seconds", 55):
            raise ValueError("The active watchdog differs from the qualification release")
        request["expected"][host]["slurm_sha256"] = (F23_STATE / "slurm.candidate.sha256").read_text().strip()
    setup = collect(host, request)
    if gate:
        effective = subprocess.check_output(["/usr/bin/scontrol", "show", "config"], text=True, timeout=7)
        flags = re.search(r"(?m)^PrologFlags\s*=\s*(\S+)", effective)
        checks = dict(setup["checks"], contain=bool(flags and
                      {"Alloc", "Contain", "RunInJob", "DeferBatch"} <= set(flags[1].split(","))))
        verified = all(checks.values())
    else:
        verified = setup["restored_configuration_sha256"] == CONFIG_PIN
    if not verified or any((OWNER / p).exists() for p in ("s", "owner.json")):
        raise ValueError(f"Observer is busy or differs from the frozen baseline: {setup['checks']}")
    manifest = request["release"]
    exact = manifest["native_artifacts_by_canary_host"]
    native = candidate["native_artifacts_by_host"][host] if gate else exact.get(host, exact["white-lion-node1"])
    predecessor = BASE / setup["release"][0]["release_id"]
    installed = verify_release(predecessor)
    baseline = dict(native)
    update = candidate.get("collector_update")
    collector = "network_connect_shutdown_collector"
    if update:
        baseline[collector] = update["baseline_by_host"][host]
        if not re.fullmatch(r"[a-f0-9]{64}", native[collector]):
            raise ValueError("Invalid collector digest")
    if (installed["artifacts"] != baseline or native["observer.so"] != candidate["unchanged_observer_sha256"]
            or sha(root/"runtime.pyz") != candidate["runtime_sha256"]):
        raise ValueError("Observer artifacts differ from F2.2")
    control = json.loads((root / "control-input.json").read_bytes())
    campaign = bool(control.get("campaign_slot") or control.get("lifecycle_control"))
    uid_candidate = candidate.get("capture_scope") == "observed-uid"
    if campaign or uid_candidate:
        site = json.loads(Path("/var/lib/ambit-readiness/site.json").read_bytes())
        for helper in ("isc_scope_e1_live", "isc_scope_s1_live", "isc_campaign_trial_lifecycle","isc_campaign_shell_site"):
            path = root / ("operator.py" if helper == "isc_campaign_shell_site" else helper + ".py")
            expected_helper = site["login"]["/nfshome/ambit-live-round1/src/ambit/" + helper + ".py"]
            if uid_candidate and helper == "isc_campaign_shell_site":
                expected_helper = candidate["operator_sha256"]
            if helper == "isc_scope_e1_live" and "nfs-open-handles-v1" in candidate:
                expected_helper = candidate["worker_launcher_sha256"]
            if uid_candidate and helper == "isc_campaign_trial_lifecycle":
                expected_helper = candidate.get("trial_lifecycle_sha256", expected_helper)
            if sha(path) != expected_helper:
                raise ValueError(f"Unverified campaign helper: {helper}")
    sustained = control.get("kind") == "sustained"
    if sustained and candidate.get("version") != "F2.4":
        raise ValueError("Sustained qualification requires F2.4")
    for launcher in ("isc_scope_e1_live.py", "isc_scope_s1_live.py"):
        expected = manifest["launchers_sha256"][launcher]
        if launcher == "isc_scope_e1_live.py" and (sustained or campaign or uid_candidate):
            expected = control["worker_launcher_sha256"]
        if launcher == "isc_scope_s1_live.py" and (campaign or uid_candidate):
            profile = json.loads(Path("/var/lib/ambit-readiness/site.json").read_bytes())
            expected = profile["login"]["/nfshome/ambit-live-round1/src/ambit/" + launcher]
        if sha(root / launcher) != expected:
            raise ValueError("Frozen operator helper differs")
    if sha(root/"isc_poll100.py") != manifest["poll_launcher_sha256"]:
        raise ValueError("Frozen cadence helper differs")
    profile = installed["capture_profile"]
    storage = dict(profile["storage"], spool=f"/var/lib/ambit/{root.name}", archive=f"/nfshome/{root.name}-{host}")
    if gate:
        storage.update(success_segment_seconds=candidate["success_segment_seconds"],
                       success_segment_bytes=candidate["success_segment_bytes"])
        if "delivery_worker_stop_seconds" in candidate:
            storage["worker_stop_seconds"] = candidate["delivery_worker_stop_seconds"]
    free = shutil.disk_usage("/var/lib/ambit").free
    if free <= storage["minimum_free_bytes"]:
        raise ValueError(f"{host} spool /var/lib/ambit has {free} free bytes; "
                         f"requires more than {storage['minimum_free_bytes']}")
    pins = dict(native, **{"runtime.pyz": candidate["runtime_sha256"]})
    incoming = root / "f22-incoming"
    incoming.mkdir(mode=0o700)
    for artifact in pins:
        source = root / artifact if artifact == "runtime.pyz" else predecessor / artifact
        if update and artifact == collector:
            source = Path("/opt/ambit/collector-updates") / native[collector]
            if sha(source) != native[collector]:
                raise ValueError("Installed UDP collector digest mismatch")
        shutil.copyfile(source, incoming / artifact)
    extension = candidate.get("nfs-open-handles-v1")
    if extension is None:
        from src.ambit.slurm_observer_release import stage_release
        release = stage_release(incoming, BASE, pins, storage_policy=storage,
                                recording_policy=profile["recording_policy"],
                                filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                                source_selection=profile["source_selection"],
                                maximum_seconds=profile["maximum_seconds"],
                                unix_socket_path_context=profile.get("unix_socket_path_context", False))
    else:
        from src.ambit.isc_campaign_capture_release import stage_campaign_capture
        release = stage_campaign_capture(incoming, BASE, pins, profile, storage, extension[host])
    pins = release["artifacts"]
    shutil.copyfile(predecessor/"observer.so", root/"observer.so")
    shutil.copyfile(next(iter(setup["poll_artifacts"]["poll100.so"])), root/"poll100.so")
    (root/"cadence.json").write_text(json.dumps({"dns_adapter_sha256": sha(root/"poll100.so")}))
    (root/"pins.json").write_text(json.dumps(pins))
    stage = dict(artifacts=pins, releases={"128-shared-default": release["release_id"]})
    if candidate.get("worker_lifetime_sha256"):
        if not (uid_candidate and gate and candidate.get("fixed_observer") and
                sha(root/"isc_worker_lifetime.py") == candidate["worker_lifetime_sha256"]):
            raise ValueError("Unverified concurrent worker dispatcher")
        stage["worker_lifetime_sha256"] = candidate["worker_lifetime_sha256"]
    if candidate.get("fixed_observer"):
        stage["fixed_observer"] = candidate["fixed_observer"]
    (root/"staged.json").write_text(json.dumps(stage))
    independent = gate and gate_config.get("name_independent") is True
    return dict(setup, campaign=campaign, control_minutes=control.get("control_minutes",20), lifecycle_control=control.get("lifecycle_control", False), f22_predecessor=release["release_id"], baseline_artifacts=native, gate=gate,
                uid_capture=independent and candidate.get("capture_scope") == "observed-uid",
                name_independent=independent, excluded_jobs=gate_config["excluded_jobs"] if independent else [],
                fail_open_on_setup_error=candidate.get("version") == "F2.4",
                spool_reserve_bytes=storage["minimum_free_bytes"], sustained=sustained,
                extra_seconds=control.get("extra_seconds", 0),
                rehearsal=control.get("kind") == "rehearsal",
                qualification=control.get("kind") in {"qualification", "rehearsal"})


def record_launcher_config(root: Path) -> None:
    """Preserve the resolved identities of Slurm configuration files before an enrolled job can launch."""
    from isc_launcher_object_catalog import inspect_site_object
    paths = ("/etc/slurm/slurm.conf", "/etc/slurm/plugstack.conf",
             "/etc/slurm/flexcluster-ambit-slurm.conf", "/etc/slurm/flexcluster-ambit.plugstack.conf",
             "/etc/slurm/flexcluster-ambit-egress.conf")
    result = dict(host=os.uname().nodename, boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                  objects={path: inspect_site_object(path) for path in paths})
    # This file is atomically installed by the root operator before gate release.
    # Record its new identity only if the generated bytes name the pinned hook and job.
    if root.name.startswith("job-") and (root/"staged.json").is_file():
        fixed = json.loads((root/"staged.json").read_bytes()).get("fixed_observer")
        job = root.name.removeprefix("job-")
        path = "/etc/slurm/plugstack.conf"
        st = Path(path).lstat()
        expected = f"optional {fixed} notice-socket=/run/ambit-slurm-observer/s observed-job={job}\n"
        if (root/"enrolled").is_file():
            expected = f"optional {fixed} notice-socket=/run/ambit-slurm-observer/s\n"
        if fixed and job.isdecimal() and not st.st_uid and not st.st_mode & 0o022 and Path(path).read_text() == expected:
            item = result["objects"][path]
            if item.get("status") == "verified" and item.get("kind") == "verified-nonlibrary":
                result["approved_job_config"] = dict(job=job, object=item["object"], ctime_ns=item["ctime_ns"])
    with (root/"launcher-config.json").open("x") as stream:
        json.dump(result, stream, sort_keys=True)


def uid_capture_scope(snapshot: str, job: str, uid: int) -> dict | None:
    """Authorize data collection independently of submitting process identity."""
    ids = re.findall(r"(?:^|\s)JobId=(\S+)", snapshot)
    users = re.findall(r"(?:^|\s)UserId=(\S+)", snapshot)
    states = re.findall(r"(?:^|\s)JobState=(\S+)", snapshot)
    if (ids != [job] or len(users) != 1 or not re.fullmatch(r"[^()]+\(" + str(uid) + r"\)", users[0])
            or states not in (["CONFIGURING"], ["RUNNING"], ["COMPLETING"])):
        return None
    return dict(job=job, uid=uid, capture_eligible=True, reason="observed-uid", ownership="unevaluated")


def worker(root: Path, host: str, *, campaign: bool = False, gate: bool = False, fail_open_on_setup_error: bool = False,
           spool_reserve_bytes: int = 0, sustained: bool = False, qualification: bool = False,
           processes=None, router=None, extra_seconds: int = 0, name_independent: bool = False, uid_capture: bool = False, excluded_jobs: tuple[str, ...] = ()) -> dict:
    from isc_scope_e1_live import capture_worker_job, command
    from isc_scope_s1_live import authority_directory, replay
    from src.ambit.isc_e1a_binding import parse_snapshot
    from src.ambit.isc_transitive_scope import ArchiveAdmission
    from src.ambit.isc_scope_admission import assess_binding
    import pwd

    folders = ("staged.json", "pins.json", "observer.so", "runtime.pyz", "poll100.so", "cadence.json")
    if "fixed_observer" in json.loads((root / "staged.json").read_bytes()):
        folders = tuple(name for name in folders if name != "observer.so")
    states = "CONFIGURING,RUNNING,COMPLETING" if gate else "RUNNING,COMPLETING"
    prefix = "acq-" + root.name.removeprefix("isc-campaign-shell-") + "-"
    window = 2450 if sustained or qualification else 1050 if gate else 420 if "-q03" in ROOT.name else 180
    deadline = time.monotonic() + window + extra_seconds
    done_grace = None
    status, jobs, seen = {}, {}, {}
    authority = authority_directory(AUTHORITY)
    authorizer = ArchiveAdmission(authority)
    from session import write_new
    write_new(AUTHORITY / f"watcher-{host}.ready", (host + "\n").encode(), 0o444)
    user = pwd.getpwnam(ACCOUNT)
    clock = lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME)

    if processes is not None:
        from isc_worker_lifetime import capture_enrolled as capture_worker_job

    while campaign or time.monotonic() < deadline:
        if router is not None and not router.is_alive():
            raise RuntimeError("worker notice router ended during capture")
        if campaign and (AUTHORITY/"trial-closed").is_file():
            break
        if not campaign and ((WORK/"agent-done.json").exists() or (AUTHORITY/"trial-closed").exists()) and done_grace is None:
            done_grace = time.monotonic() + 30
        if done_grace is not None and time.monotonic() > done_grace:
            break
        output = command("/usr/bin/squeue", "--noheader", f"--user={ACCOUNT}", f"--nodelist={host}",
                         f"--states={states}", "--format=%i|%j")
        for line in output.splitlines():
            job, name = line.split("|", 1)
            if (job in jobs or (processes is not None and job in processes.children) or job in excluded_jobs or not job.isdecimal()
                    or not name_independent and not name.startswith(prefix)):
                continue
            raw = subprocess.run(["/usr/bin/scontrol", "-o", "show", "job", job],
                                 text=True, capture_output=True, timeout=5)
            if raw.returncode:
                continue
            if uid_capture:
                scope = uid_capture_scope(raw.stdout, job, user.pw_uid)
                if scope is None:
                    continue
            else:
                try:
                    snapshot = parse_snapshot(raw.stdout)
                except (KeyError, ValueError):
                    continue
                if snapshot["uid"] != user.pw_uid or not name_independent and snapshot["workdir"] != str(WORK):
                    continue
            target = Path(f"/sys/fs/cgroup/system.slice/slurmstepd.scope/job_{job}")
            if not target.is_dir():
                status[job] = dict(flagged=True, reason="job-cgroup-not-yet-present")
                continue
            first_seen = seen.setdefault(job, clock())
            verdict = scope if uid_capture else authorizer.examine(snapshot)
            eligible = verdict["capture_eligible"] if uid_capture else verdict["admitted"]
            admitted_at = clock() if eligible else None
            status[job] = verdict
            if not name_independent and name.endswith("-delayed"):
                status[job] = dict(verdict, flagged=True, reason="deliberately-withheld-admission")
                continue
            if not eligible:
                continue
            subset = root / ("job-" + job)
            subset.mkdir(mode=0o700)
            for filename in folders:
                os.link(root / filename, subset / filename)
            (subset/"scontrol.txt").write_text(raw.stdout)
            bound = {}

            def unavailable(reason):
                group = target.stat().st_ino
                boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
                write_new(F23_STATE/"ready"/(job+".json"), json.dumps(dict(
                    host=host, boot=boot, job=job, uid=user.pw_uid, admitted=True, cgroup_id=group,
                    status="unavailable", failure_reason=reason, failed_ns=clock())).encode(), 0o400)

            def record_ready(binding):
                if uid_capture:
                    record_launcher_config(subset)
                bound.update(binding)
                if gate:
                    marker = F23_STATE/"ready"/(job+".json")
                    write_new(marker, json.dumps(dict(
                        host=host, boot=binding["boot_id"], job=job, uid=user.pw_uid, admitted=eligible,
                        cgroup_id=binding["target_cgroup_id"],
                        worker_admission_ns=admitted_at,
                        collectors_ready_ns=binding["collectors_ready_boottime_ns"],
                        ready_publication_begin_ns=clock())).encode(), 0o400)

            def run_job():
                try:
                    free = shutil.disk_usage("/var/lib/ambit").free
                    if fail_open_on_setup_error and free <= spool_reserve_bytes:
                        unavailable("spool-reserve")
                        jobs[job] = dict(status="failed", reason="spool-reserve", admission=verdict,
                                         available_bytes=free, minimum_free_bytes=spool_reserve_bytes)
                        (subset/"qualification.json").write_text(json.dumps(jobs[job], sort_keys=True))
                        return
                    options = {"until_retired": True} if campaign else {"notice_seconds": 2260} if sustained else {}
                    report = capture_worker_job(subset, job, record_ready,
                                                authority=None if uid_capture else authority, admission=None if uid_capture else verdict, **options)
                    if fail_open_on_setup_error and not bound:
                        unavailable("capture-setup-failed")
                    body_path = WORK / f"body-{job}.json"
                    body = json.loads(body_path.read_bytes()) if body_path.is_file() else {}
                    at = body.get("boottime_ns") if body.get("host") == host else None
                    coverage = assess_binding(capture_started_ns=first_seen, cgroup_first_seen_ns=first_seen,
                                              cgroup_absent_at_start=False,
                                              binding_ready_ns=bound.get("collectors_ready_boottime_ns"),
                                              event_times_ns=[at] if at else [])
                    jobs[job] = dict(status="partial", coverage=coverage, body=body, admission=verdict,
                                     terminal=report["terminal"], stack_restored=report["stack_restored"])
                    if report["terminal"].get("setup_ready") and report["terminal"].get("capture_lifecycle_complete"):
                        replay(subset, report)
                        jobs[job]["status"] = "retained"
                except (OSError, ValueError, KeyError, TimeoutError, subprocess.SubprocessError) as error:
                    jobs[job] = dict(jobs.get(job, {}), status="failed", reason=str(error), admission=verdict)
                (subset/"qualification.json").write_text(json.dumps(jobs[job], sort_keys=True))
            if processes is None:
                run_job()
            else:
                write_new(subset/"enrolled", job.encode(), 0o400)
                processes.start(job, run_job)
        time.sleep(0.125)
    return dict(observed=jobs, flagged=status)


def observed_worker(setup: dict, host: str) -> dict:
    from hashlib import sha256
    from isc_scope_e1_live import BASE, STACK, digest
    from session import replace_stack, write_new
    from src.ambit.slurm_observer_deployment import optional_stack, read_active_stack
    from src.ambit.slurm_observer_release import verify_release

    svc = (128, 128)
    old = read_active_stack(STACK, service_directory_owner=svc)
    match = re.fullmatch(rb"optional /opt/ambit/slurm-observer/([a-f0-9]{64})/observer\.so notice-socket=/run/ambit-slurm-observer/s\n", old)
    if not match or sha256(old).hexdigest() != setup["idle_stack_sha256"]:
        raise ValueError("Idle worker hook differs from the verified baseline")
    idle_dir = BASE / match[1].decode()
    for name in ("observer.so", "runtime.pyz"):
        if digest(idle_dir/name) != setup["baseline_artifacts"][name]:
            raise ValueError("Idle hook bytes differ from the frozen baseline")
    prepared = BASE / setup["f22_predecessor"]
    candidate = verify_release(prepared)["plugstack"].encode()
    if candidate != optional_stack(prepared/"observer.so"):
        raise ValueError("Worker predecessor is not the verified unscoped hook")
    stage = json.loads((ROOT/"staged.json").read_bytes())
    concurrent = bool(stage.get("worker_lifetime_sha256"))
    if concurrent:
        fixed = Path(stage["fixed_observer"])
        if digest(fixed) != stage["artifacts"]["observer.so"]:
            raise ValueError("Fixed worker observer differs from release")
        candidate = optional_stack(fixed)
    write_new(ROOT/"idle-stack.backup", old)
    replace_stack(STACK, old, candidate, service_owner=svc)
    try:
        from contextlib import ExitStack
        with ExitStack() as lifetime:
            processes = router = None
            if concurrent:
                from isc_scope_e1_live import OWNER
                from isc_worker_lifetime import JobProcesses, worker_notices
                router = lifetime.enter_context(worker_notices(ROOT, OWNER/"s"))
                processes = lifetime.enter_context(JobProcesses())
            result = worker(ROOT, host, processes=processes, router=router, campaign=setup["campaign"], gate=setup["gate"],
                        fail_open_on_setup_error=setup["fail_open_on_setup_error"],
                        spool_reserve_bytes=setup["spool_reserve_bytes"], sustained=setup["sustained"],
                        qualification=setup["qualification"], extra_seconds=setup["extra_seconds"], name_independent=setup["name_independent"],
                        uid_capture=setup["uid_capture"], excluded_jobs=setup["excluded_jobs"])
    finally:
        replace_stack(STACK, candidate, old, service_owner=svc)
    if concurrent:
        for subset in ROOT.glob("job-*/enrolled"):
            report = json.loads((subset.parent/"qualification.json").read_bytes())
            result["observed"][subset.read_text()] = report
    return dict(result, restored_idle_hook=read_active_stack(STACK, service_directory_owner=svc) == old)


def main() -> None:
    import fcntl

    if os.getuid() != 0 or not re.fullmatch(r"/var/tmp/isc-campaign-shell-[a-z0-9]+", str(ROOT)):
        raise ValueError("Private qualification operator directory required")
    host = os.uname().nodename
    if host not in (*HOSTS, "white-lion-login"):
        raise ValueError("Unexpected qualification host")
    sys.path[:0] = [str(ROOT/"runtime.pyz"), str(ROOT)]
    with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        setup = prepare(ROOT)
        if host == "white-lion-login":
            if setup["uid_capture"]:
                record_launcher_config(ROOT)
            import isc_scope_s1_live as supervisor
            from isc_scope_e1_live import wait_for

            # Preflight the observer sessions before entering the controller. Slurm
            # job scripts themselves have no wait on evidence or admission.
            def ready():
                return True if all((AUTHORITY/f"watcher-{worker_host}.ready").is_file()
                                   for worker_host in HOSTS) else None

            wait_for(ready, seconds=90)
            supervisor.LABEL, supervisor.SPOOL, supervisor.GATES = ROOT.name, WORK, AUTHORITY
            timeout = (2340 if setup["sustained"] or setup["qualification"] else 975 if setup["gate"]
                       else 395 if (ROOT/"scientific-fixture.tar.gz").is_file() else 140)
            if setup["lifecycle_control"]:
                from isc_campaign_trial_lifecycle import verify_limit, drain
                minutes = setup["control_minutes"]
                verify_limit(minutes, ROOT/"after-activation.json")
                try:
                    result = supervisor.controller(ROOT, timeout=520, minutes=minutes, budget=330 if minutes==20 else 75,
                                                   arguments=(str(HERMES_PYTHON), str(WORK)))
                finally:
                    drain(time.monotonic())
                    (AUTHORITY/"trial-closed").touch()
            elif setup["rehearsal"]:
                timeout += setup["extra_seconds"]
                import threading
                import reserve
                if reserve.must_stop(reserve.available_bytes(), None) or reserve.check_window():
                    raise ValueError("Rehearsal needs shared headroom and an empty dedicated account queue")
                finished = threading.Event()
                guard = threading.Thread(target=reserve.monitor, args=(ROOT, finished))
                guard.start()
                try:
                    wait_for(lambda: (ROOT/"reserve-watchdog.jsonl").exists(), seconds=10)
                    launch = json.loads((ROOT/"launch.json").read_bytes())
                    if setup["uid_capture"] and launch.get("launcher_binding_policy") == "observed-uid-v2":
                        supervisor.ENV = dict(supervisor.ENV, SLURM_CONF="/opt/ambit/launcher-receipt-q1/slurm.conf",
                                              BASH_ENV="/etc/profile.d/ambit-site-modules.sh")
                    receiver = None
                    if launch.get("cohort") == "option-b":
                        from isc_campaign_call_witness import BoundaryReceiver, STORE
                        policy = json.loads((ROOT/"policy.json").read_bytes())
                        project = Path(policy["project"])
                        slot = project.parent.name
                        if project != Path("/nfshome/ambit-projects")/slot/"project" or launch.get("slot", slot) != slot:
                            raise ValueError("Operator trial identity differs from project")
                        receiver = BoundaryReceiver(STORE/slot, slot, 39200065)
                    lifecycle = {}
                    if setup["campaign"]:
                        from isc_campaign_trial_lifecycle import verify_limit
                        minutes = launch["partition_minutes"]
                        verify_limit(minutes, ROOT/"after-activation.json")
                        from isc_campaign_trial_profile import trial_seconds
                        lifecycle = dict(minutes=minutes, budget=trial_seconds(launch["workflow"], launch))
                    result = supervisor.controller(ROOT, timeout=timeout, arguments=(str(HERMES_PYTHON), str(WORK)),
                                                   boundary_receiver=receiver, **lifecycle)
                finally:
                    finished.set()
                    guard.join()
                    if setup["campaign"]:
                        from isc_campaign_trial_lifecycle import drain
                        # An exceptional supervisor exit ends the trial. Preserve workers until Slurm drains.
                        drain(time.monotonic())
                    (AUTHORITY/"trial-closed").touch()
                result["storage_stop"] = (ROOT/"reserve-stop").exists()
            elif setup["uid_capture"] and (ROOT/"candidate.json").is_file() and json.loads(
                    (ROOT/"candidate.json").read_bytes()).get("enrolled_qualification") is True:
                from isc_campaign_call_witness import BoundaryReceiver, STORE
                receiver = BoundaryReceiver(STORE/ROOT.name, ROOT.name, 39200065)
                result = supervisor.controller(ROOT, timeout=timeout, boundary_receiver=receiver)
            else:
                result = supervisor.controller(ROOT, timeout=timeout, arguments=(str(HERMES_PYTHON), str(WORK)))
        else:
            result = observed_worker(setup, host)
        result["restored_configuration_sha256"] = setup["restored_configuration_sha256"]
        result["host"] = host
        (ROOT/"qualification.json").write_text(json.dumps(result, sort_keys=True))
        print(json.dumps({"host": host, "status": "retained", "qualification": str(ROOT/"qualification.json")}))


if __name__ == "__main__":
    main()
