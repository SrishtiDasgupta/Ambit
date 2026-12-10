"""White Lion operator for the Hermes login-only fixed latency workload."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import time

from isc_hermes_login_burst import ORDER, summarize

TOOLS = Path(__file__).resolve().parent
HOST = "white-lion-login"
CHANNELS = {"process", "success", "filesystem", "network-connect", "network-dns"}
COHORT_LOCAL_BUDGET = 1024 ** 3
ARM_LOCAL_BUDGET = 64 * 1024 ** 2


def one(output: Path, block: int, position: int, mode: str, count: int, restored: dict) -> dict:
    import isc_scope_e1_live as scope
    from src.ambit.slurm_observer_release import verify_release

    arm = output / f"b{block:02d}-{position}"
    arm.mkdir(mode=0o755)
    name = f"{output.name}-{arm.name}"
    release_id = restored["release"][0]["release_id"]
    profile = dict(verify_release(scope.BASE / release_id)["capture_profile"])
    profile.pop("filesystem_capture_cgroup", None)
    poll_path = next(iter(restored["poll_artifacts"]["poll100.so"]))
    shutil.copyfile(poll_path, arm / "poll100.so")
    (arm / "cadence.json").write_text(json.dumps({"dns_adapter_sha256": scope.digest(arm / "poll100.so")}))
    project_hashes = verify_release(scope.BASE / release_id)["artifacts"]
    (arm / "staged.json").write_text(json.dumps(dict(
        releases={"128-shared-default": release_id}, artifacts=project_hashes)))
    group_parent = Path("/sys/fs/cgroup/ambit-observed")
    group_parent.mkdir(exist_ok=True)
    group = group_parent / name
    group.mkdir()
    user = pwd.getpwnam("user_srishti")
    work = arm / "work"
    work.mkdir(mode=0o700)
    os.chown(work, user.pw_uid, user.pw_gid)
    manifest = TOOLS / "hermes.json"
    executable = json.loads(manifest.read_bytes())["runtime"]["executable"]
    child = None
    affinity = os.sched_getaffinity(0)
    report = dict(block=block, position=position, mode=mode, count=count)
    limit = time.monotonic() + 1800

    def enter():
        (group / "cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(user.pw_name, user.pw_gid)
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)

    def start(_binding):
        nonlocal child
        with (arm / "driver.log").open("xb") as log:
            child = subprocess.Popen([executable, "-B", str(TOOLS / "isc_hermes_login_burst.py"),
                                      str(work), str(manifest), str(TOOLS / "plugin"), str(count)],
                                     stdout=log, stderr=subprocess.STDOUT, preexec_fn=enter,
                                     env={"PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": user.pw_dir})

    def done():
        if time.monotonic() > limit:
            raise TimeoutError("login arm exceeded its allotted time")
        return child is not None and child.poll() is not None

    try:
        if mode == "default":
            profile.update(capture_cgroup=str(group), observed_cgroup=scope.cgroup_scope(arm, "controller", name),
                           storage=dict(profile["storage"], spool=f"/var/lib/ambit/{name}", archive=f"/nfshome/{name}"))
            capture = scope.native_capture(arm, {"capture_profile": profile}, start, done)
            terminal = capture["terminal"]
            report.update(terminal=terminal, cadence=capture["cadence"])
            if (not terminal["capture_lifecycle_complete"]
                    or set(terminal["storage"]["archive_terminal_receipts"]) != CHANNELS):
                raise ValueError("DEFAULT did not close every login archive")
        else:
            start({})
            child.wait(timeout=1800)
        if child is None or child.poll() != 0:
            failure = work / "failure.json"
            if failure.is_file():
                report["command_failure"] = json.loads(failure.read_bytes())
            report["driver_log_tail"] = (arm / "driver.log").read_text(errors="replace")[-5000:]
            raise ValueError("the Hermes timing driver failed")
        report.update(json.loads((work / "result.json").read_bytes()))
    except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as error:
        report["error"] = repr(error)
    finally:
        if child is not None and child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        group.rmdir()
        os.sched_setaffinity(0, affinity)
    return report


def main():
    sys.path.insert(0, str(TOOLS / "runtime.pyz"))
    from isc_f2_restoration_check import CONFIG_PIN, collect, sha
    from src.ambit.slurm_observer_release import verify_release

    action, label, smoke_label = sys.argv[1:]
    if action not in ("smoke", "run") or os.uname().nodename != HOST:
        raise ValueError("invalid mode or host")
    request = json.loads((TOOLS / "restoration.json").read_bytes())
    output = Path("/var/tmp") / label
    with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        output.mkdir()
        restored = collect(HOST, request)
        report = dict(action=action, before=restored, arms=[])
        try:
            if restored["restored_configuration_sha256"] != CONFIG_PIN:
                raise ValueError("login did not pass the frozen F2 configuration check")
            if sha(TOOLS / "runtime.pyz") != request["release"]["native_artifacts_by_canary_host"][HOST]["runtime.pyz"]:
                raise ValueError("frozen F2 runtime differs")
            launcher = Path(restored["frozen_launchers"][0])
            poll_launcher = Path(next(iter(restored["poll_artifacts"]["isc_poll100.py"])))
            shutil.copyfile(launcher, output / launcher.name)
            shutil.copyfile(poll_launcher, output / poll_launcher.name)
            sys.path.insert(0, str(output))
            from isc_scope_e1_live import BASE

            profile = verify_release(BASE / restored["release"][0]["release_id"])["capture_profile"]
            storage = profile["storage"]
            minimum = storage["minimum_free_bytes"]
            spool = Path(storage["spool"]).parent
            available = shutil.disk_usage(spool).free
            report["local_disk_before"] = dict(path=str(spool), free_bytes=available, spool_reserve_bytes=minimum)
            if available <= minimum + (COHORT_LOCAL_BUDGET if action == "run" else ARM_LOCAL_BUDGET):
                raise ValueError("insufficient free disk above the frozen spool reserve for this cohort")
            if action == "run":
                smoke = json.loads((Path("/var/tmp") / smoke_label / "report.json").read_bytes())
                if (smoke.get("error") or len(smoke["arms"]) != 2 or any("error" in row for row in smoke["arms"])
                        or smoke["after"]["restored_configuration_sha256"] != CONFIG_PIN):
                    raise ValueError("both smoke treatments must pass before measurement")
            order = ((0, 1, "off"), (0, 2, "default")) if action == "smoke" else (
                (block, pos, mode) for block in range(1, 7) for pos, mode in enumerate(ORDER, 1))
            for block, position, mode in order:
                before_bytes = shutil.disk_usage(spool).free
                if before_bytes <= minimum + ARM_LOCAL_BUDGET:
                    raise ValueError("the available local disk fell below the next arm budget")
                row = one(output, block, position, mode, 6 if action == "smoke" else 1000, restored)
                row["local_disk_bytes"] = [before_bytes, shutil.disk_usage(spool).free]
                report["arms"].append(row)
                (output / "report.json").write_text(json.dumps(report) + "\n")
                if "error" in row and action == "smoke":
                    raise ValueError("Hermes smoke did not pass")
            report["analysis"] = summarize(report["arms"])
        except Exception as error:
            report["error"] = repr(error)
        finally:
            report["after"] = collect(HOST, request)
            (output / "report.json").write_text(json.dumps(report) + "\n")
        if "error" in report or any("error" in row for row in report["arms"]) or report["after"]["restored_configuration_sha256"] != CONFIG_PIN:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
