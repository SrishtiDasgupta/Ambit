"""Live operator for the pinned E902 replay, callable only after E2b."""
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import subprocess
import sys
import time

BASE = Path("/var/tmp/isc-e2b-208-tools-v07")
ROOT = Path(__file__).resolve().parent
RELEASE = "ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab"
sys.path[:0] = [str(ROOT/"runtime.pyz"), str(BASE)]


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cpu_ticks(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
    return int(fields[11])+int(fields[12])


def one(output, slug, mode, trace, profile):
    import isc_scope_e1_live as scope
    from src.ambit.filesystem_sensor_abi import _RECORD
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records

    root = output/slug
    root.mkdir(mode=0o755)
    name = f"ambit-h-{output.name}-{slug}"
    parent = Path("/sys/fs/cgroup/ambit-observed")
    parent.mkdir(exist_ok=True)
    group = parent/name
    group.mkdir()
    acct = pwd.getpwnam("user_srishti")
    child = None
    affinity = os.sched_getaffinity(0)
    starter, ender = {}, {}
    before_steal, after_steal = None, None
    report = dict(arm=slug, mode=mode, release_sha256=RELEASE)
    path = root/"outside-witness"
    path.write_text("outside-scope control\n")
    for filename in ("cadence.json","poll100.so","staged.json"):
        shutil.copy2(BASE/filename,root/filename)

    def enter():
        (group/"cgroup.procs").write_text(str(os.getpid()))
        os.initgroups(acct.pw_name,acct.pw_gid)
        os.setgid(acct.pw_gid)
        os.setuid(acct.pw_uid)

    workspace = root/"workspace"
    workspace.mkdir(mode=0o700)
    os.chown(workspace,acct.pw_uid,acct.pw_gid)
    run = workspace/"trace"

    def start(binding):
        nonlocal child, before_steal
        marker = subprocess.run(["/bin/cat",path],check=True,capture_output=True)
        if marker.stdout != b"outside-scope control\n":
            raise ValueError("the independent outside-scope open failed")
        report["outside_cgroup"] = Path("/proc/self/cgroup").read_text()
        for role, pid in binding.get("collector_pids",{}).items():
            starter[role] = (pid,cpu_ticks(pid))
        before_steal = Path("/proc/stat").read_text().splitlines()[0]
        with (root/"driver.log").open("xb") as log:
            child = subprocess.Popen([trace["runtime"]["executable"],"-B",ROOT/"hermes_trace_replay.py",
                run,ROOT/"hermes_trace.json",ROOT/"forcing.dly",ROOT/"plugin"],
                preexec_fn=enter,stdout=log,stderr=subprocess.STDOUT,
                env=dict(PATH="/usr/bin:/bin",LC_ALL="C",TZ="UTC",HOME=acct.pw_dir))

    def done():
        nonlocal after_steal
        if child is None or child.poll() is None:
            return False
        for role,(pid,_) in starter.items():
            ender[role] = cpu_ticks(pid)
        after_steal = Path("/proc/stat").read_text().splitlines()[0]
        return True

    try:
        if mode=="default":
            scope_id = scope.cgroup_scope(root,"controller",name)
            selected = dict(profile,capture_cgroup=str(group),observed_cgroup=scope_id,
                storage=dict(profile["storage"],spool=f"/var/lib/ambit/{name}",archive=f"/nfshome/{name}"))
            evidence = scope.native_capture(root,dict(capture_profile=selected),start,done)
            terminal = evidence["terminal"]
            report["terminal"] = terminal
            expected = {"process","success","filesystem","network-connect","network-dns"}
            if not terminal["capture_lifecycle_complete"] or set(terminal["storage"]["archive_terminal_receipts"]) != expected:
                raise ValueError("DEFAULT delivery did not close on login")
            archive = terminal["storage"]["archive_terminal_receipts"]["filesystem"]
            store = FilesystemArchive(Path(archive["archive_root"]),create=False)
            records = iter_archive_records(store,archive["stream_id"],
                                          expected_terminal_sha256=archive["terminal_sha256"])
            if any(_RECORD.unpack(raw)[-4].rstrip(b"\0")==os.fsencode(path) for raw in records):
                raise ValueError("the independent outside-scope open leaked into the trace")
            report["outside_scope_exclusion_verified"] = True
        else:
            start({})
            child.wait(timeout=300)
            done()
        if child is None or child.returncode != 0:
            raise ValueError("the installed Hermes replay did not pass")
        report["trace"] = read(run/"trace-result.json")
        report["collector_cpu_seconds"] = {
            role:(ender[role]-ticks)/os.sysconf("SC_CLK_TCK") for role,(_,ticks) in starter.items()
        }
        report["cpu_ticks"] = [before_steal,after_steal]
    except Exception as error:
        report["error"] = repr(error)
    finally:
        if child is not None and child.poll() is None:
            child.send_signal(signal.SIGTERM)
            child.wait(timeout=10)
        group.rmdir()
        os.sched_setaffinity(0,affinity)
        (root/"result.json").write_text(json.dumps(report,indent=2,sort_keys=True)+"\n")
    return report


def main():
    from src.ambit.slurm_observer_release import verify_release
    import isc_scope_e1_live as scope
    from isc_e2b_fingerprint import read_packages

    label, action = sys.argv[1:]
    if os.uname().nodename != "white-lion-login" or action not in ("smoke","run"):
        raise ValueError("invalid Hermes replay host or action")
    if any((scope.OWNER/f).exists() for f in ("s","owner.json")):
        raise ValueError("login already has active observer ownership")
    if sha(ROOT/"runtime.pyz") != "a00eb365774a00aa27d4623afd543a02b928949f528f9faedbf80bb7c089ccb3":
        raise ValueError("the installed F2 runtime differs")
    stamp = read(ROOT/"login-fingerprint.json")
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    if (os.uname().release,boot,sha(Path("/sys/kernel/btf/vmlinux")),sha(Path("/etc/slurm/slurm.conf"))) != (
        stamp["kernel"],stamp["boot_id"],stamp["btf_sha256"],stamp["slurm_conf_sha256"]
    ) or read_packages() != stamp["packages"]:
        raise ValueError("login differs from the E2b continuation fingerprint")
    base = read(BASE/"staged.json")
    release = verify_release(scope.BASE/base["releases"]["128-shared-default"])
    if release["artifacts"] != base["artifacts"] or any(
        release["artifacts"][role] != pin for role,pin in stamp["artifacts_sha256"]["default"].items()
    ):
        raise ValueError("the frozen DEFAULT control artifacts differ")
    profile = dict(release["capture_profile"])
    profile.pop("filesystem_capture_cgroup",None)
    if profile["source_selection"]!="benchmark-minus-transfer-v1" or profile["filesystem_ring_capacity_bytes"]!=134217728:
        raise ValueError("the login profile differs from F2 DEFAULT")
    trace = read(ROOT/"hermes_trace.json")
    output = Path("/var/tmp")/label
    output.mkdir()
    if action=="run" and not Path("/var/tmp/isc-h-hermes-smoke/smoke-passed").is_file():
        raise ValueError("verify the two live smoke arms before timing")
    assignments = [(1,i,m) for i,m in enumerate(("off","default"),1)] if action=="smoke" else [
        (block,index,mode) for block in range(1,7)
        for index,mode in enumerate(("off","default","default","off"),1)]
    results = []
    for block,index,mode in assignments:
        result = one(output,f"b{block:02d}-{index}",mode,trace,profile)
        results.append(result)
        print(result["arm"],result.get("error","pass"),flush=True)
        (output/"arms.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")
    if all("error" not in row for row in results):
        if action=="smoke":
            (output/"smoke-passed").touch()
    else:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
