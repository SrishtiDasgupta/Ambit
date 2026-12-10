"""Run the F2.2 CLI matrix using the existing scoped login observer."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent


def run() -> dict:
    from isc_f2_restoration_check import CONFIG_PIN, collect, sha
    from isc_scope_e1_live import BASE, OWNER
    import isc_scope_s1_live as supervisor
    from src.ambit.slurm_observer_release import stage_release, verify_release

    host = os.uname().nodename
    if host != "white-lion-login" or os.geteuid() != 0:
        raise ValueError("the E1 matrix observer requires the trusted login operator")
    candidate = json.loads((ROOT / "candidate.json").read_bytes())
    request = json.loads((ROOT / "restoration.json").read_bytes())
    setup = collect(host, request)
    if setup["restored_configuration_sha256"] != CONFIG_PIN or any((OWNER / p).exists() for p in ("s", "owner.json")):
        raise ValueError("the login observer is not idle at the frozen configuration")
    manifest = request["release"]
    native = manifest["native_artifacts_by_canary_host"][host]
    predecessor = BASE / setup["release"][0]["release_id"]
    installed = verify_release(predecessor)
    if installed["artifacts"] != native or native["observer.so"] != candidate["unchanged_observer_sha256"]:
        raise ValueError("the pinned native observer differs")
    if (sha(ROOT / "runtime.pyz") != candidate["runtime_sha256"]
            or sha(ROOT / "f21-release.json") != candidate["predecessor_sha256"]):
        raise ValueError("the F2.2 runtime or predecessor differs")
    for launcher in ("isc_scope_e1_live.py", "isc_scope_s1_live.py"):
        if sha(ROOT / launcher) != manifest["launchers_sha256"][launcher]:
            raise ValueError("the frozen launcher differs")
    if sha(ROOT / "isc_poll100.py") != manifest["poll_launcher_sha256"]:
        raise ValueError("the frozen poll launcher differs")
    profile = installed["capture_profile"]
    storage = dict(profile["storage"], spool=f"/var/lib/ambit/{ROOT.name}", archive=f"/nfshome/{ROOT.name}-login")
    if shutil.disk_usage("/var/lib/ambit").free <= storage["minimum_free_bytes"] + 256 * 1024**2:
        raise ValueError("local storage below the qualified spool margin")
    pins = dict(native, **{"runtime.pyz": candidate["runtime_sha256"]})
    incoming = ROOT / "f22-incoming"
    incoming.mkdir(mode=0o700)
    for artifact in pins:
        source = ROOT / artifact if artifact == "runtime.pyz" else predecessor / artifact
        shutil.copyfile(source, incoming / artifact)
    release = stage_release(incoming, BASE, pins, storage_policy=storage,
                            recording_policy=profile["recording_policy"],
                            filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                            source_selection=profile["source_selection"],
                            maximum_seconds=profile["maximum_seconds"],
                            unix_socket_path_context=profile.get("unix_socket_path_context", False))
    shutil.copyfile(predecessor / "observer.so", ROOT / "observer.so")
    shutil.copyfile(next(iter(setup["poll_artifacts"]["poll100.so"])), ROOT / "poll100.so")
    (ROOT / "cadence.json").write_text(json.dumps({"dns_adapter_sha256": sha(ROOT / "poll100.so")}))
    (ROOT / "pins.json").write_text(json.dumps(pins))
    (ROOT / "staged.json").write_text(json.dumps(
        dict(artifacts=pins, releases={"128-shared-default": release["release_id"]})))
    supervisor.LABEL = ROOT.name
    supervisor.SPOOL = Path("/nfshome/user_srishti") / ROOT.name
    supervisor.GATES = Path("/nfshome/ambit-isc-admission") / ROOT.name
    result = supervisor.controller(ROOT, timeout=1000)
    result["setup"] = setup
    result["after"] = collect(host, request)
    return result


if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]
    with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(), sort_keys=True))
