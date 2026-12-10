"""Run a Darshan workload fixture through the frozen F2.1 scope launchers."""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Iterator

ROOT = Path(__file__).resolve().parent
HOST = os.uname().nodename
LOGIN = "white-lion-login"
NODES = tuple(f"white-lion-node{n}" for n in range(6, 10))


@contextmanager
def worker_hook(predecessor: dict, release: dict, candidate: dict, expected_stack_hash: str) -> Iterator[dict]:
    """Run the pinned launcher with a verified release behind its idle hook."""
    from isc_scope_e1_live import BASE, STACK
    from session import replace_stack
    from src.ambit.slurm_observer_deployment import read_active_stack

    owner = (128, 128)
    original = read_active_stack(STACK, service_directory_owner=owner)
    if hashlib.sha256(original).hexdigest() != expected_stack_hash:
        raise ValueError("the worker idle hook changed during E4 staging")
    passive = BASE / candidate["predecessor_sha256"]
    expected_hook = (
        f"optional {passive}/observer.so notice-socket=/run/ambit-slurm-observer/s\n"
    ).encode()
    if original != expected_hook or (passive / "release.json").exists():
        yield {"original_sha256": expected_stack_hash, "temporary_verified_hook": False}
        return
    if hashlib.sha256((passive / "observer.so").read_bytes()).hexdigest() != release["artifacts"]["observer.so"]:
        raise ValueError("the worker hook binary differs from the verified release")
    if predecessor["artifacts"]["observer.so"] != release["artifacts"]["observer.so"]:
        raise ValueError("the verified predecessor hook binary differs")
    replacement = release["plugstack"].encode()
    replace_stack(STACK, original, replacement, service_owner=owner)
    try:
        yield {"original_sha256": expected_stack_hash, "temporary_verified_hook": True,
               "temporary_sha256": hashlib.sha256(replacement).hexdigest(),
               "temporary_release": release["release_id"]}
    finally:
        replace_stack(STACK, replacement, original, service_owner=owner)


def run() -> dict:
    from isc_f2_restoration_check import CONFIG_PIN, collect, sha
    from isc_scope_e1_live import BASE, OWNER
    from src.ambit.slurm_observer_release import stage_release, verify_release
    import isc_scope_s1_live as s1
    import isc_scope_s2_live as s2

    plan = json.loads((ROOT / "plan.json").read_bytes())
    label, case = plan["label"], plan["case"]
    if (HOST not in (LOGIN, *NODES) or os.geteuid() != 0 or tuple(plan["nodes"]) != NODES
            or ROOT != Path("/var/tmp") / label or plan["route"] not in ("noaa-s1", "gr4j-s2b")):
        raise ValueError("unexpected E4 fixture host, assignment or custody")
    request = json.loads((ROOT / "restoration.json").read_bytes())
    setup = collect(HOST, request)
    if setup["restored_configuration_sha256"] != CONFIG_PIN or any((OWNER / f).exists() for f in ("s", "owner.json")):
        raise ValueError("host does not have the idle frozen F2 configuration")
    darshan_artifacts = {}
    if HOST != LOGIN:
        qualification = json.loads((ROOT / "darshan.json").read_bytes())
        for role, expected in (("library", plan["darshan_library"]), ("parser", "/opt/ambit/darshan-3.4.7/bin/darshan-parser")):
            pin = qualification[role]
            actual = sha(Path(expected))
            if expected != pin["path"] or actual != pin["sha256"]:
                raise ValueError(f"worker Darshan {role} differs from the qualification")
            darshan_artifacts[role] = {"path": expected, "sha256": actual}
    else:
        for name, pin in plan["inputs_sha256"].items():
            if sha(ROOT / name) != pin:
                raise ValueError("controller fixture input differs")
    candidate = json.loads((ROOT / "f21-release.json").read_bytes())
    f2 = ROOT / "f2-release.json"
    if (sha(ROOT / "f21-release.json") != plan["release_manifest_sha256"]
            or candidate["version"] != "F2.1" or sha(f2) != candidate["predecessor_sha256"]
            or json.loads(f2.read_bytes()) != request["release"]):
        raise ValueError("the E4 release pin or F2 predecessor differs")
    native = request["release"]["native_artifacts_by_canary_host"]
    baseline = native.get(HOST, native["white-lion-node1"])
    if baseline["observer.so"] != candidate["unchanged_observer_sha256"]:
        raise ValueError("the F2.1 observer pin differs from the idle baseline")
    pins = {**baseline, "runtime.pyz": candidate["runtime_sha256"]}
    poll = next(iter(setup["poll_artifacts"]["poll100.so"]))
    shutil.copyfile(poll, ROOT / "poll100.so")
    (ROOT / "cadence.json").write_text(json.dumps({"dns_adapter_sha256": sha(Path(poll))}))
    for artifact in ("observer.so", "runtime.pyz"):
        if sha(ROOT / artifact) != pins[artifact]:
            raise ValueError(f"{artifact} differs from F2.1")
    for launcher in ("isc_scope_e1_live.py", "isc_scope_s1_live.py", "isc_scope_s2_live.py"):
        if sha(ROOT / launcher) != request["release"]["launchers_sha256"][launcher]:
            raise ValueError(f"{launcher} differs from F2")
    if sha(ROOT / "isc_poll100.py") != request["release"]["poll_launcher_sha256"]:
        raise ValueError("F2 poll launcher differs")
    source = BASE / setup["release"][0]["release_id"]
    predecessor = verify_release(source)
    if predecessor["artifacts"] != baseline:
        raise ValueError("the installed native baseline differs")
    profile = predecessor["capture_profile"]
    storage = dict(profile["storage"], spool=f"/var/lib/ambit/{label}", archive=f"/nfshome/{label}-{HOST}")
    if shutil.disk_usage("/var/lib/ambit").free <= storage["minimum_free_bytes"] + 256 * 1024**2:
        raise ValueError("local spool does not have the qualified 256 MiB headroom above reserve")
    incoming = ROOT / "f21-incoming"
    incoming.mkdir(mode=0o700)
    for artifact in pins:
        shutil.copyfile(ROOT / artifact if artifact in ("observer.so", "runtime.pyz") else source / artifact,
                        incoming / artifact)
    release = stage_release(
        incoming, BASE, pins, storage_policy=storage,
        filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
        recording_policy=profile["recording_policy"], maximum_seconds=profile["maximum_seconds"],
        unix_socket_path_context=profile.get("unix_socket_path_context", False),
        source_selection=profile["source_selection"],
    )
    (ROOT / "pins.json").write_text(json.dumps(pins))
    (ROOT / "staged.json").write_text(json.dumps(dict(
        artifacts=pins, releases={"128-shared-default": release["release_id"]})))
    for lifecycle in (s1, s2):
        lifecycle.LABEL, lifecycle.CASE, lifecycle.NODES = label, case, NODES
        lifecycle.SPOOL = Path("/nfshome/user_srishti") / label
        lifecycle.GATES = Path("/nfshome/ambit-isc-admission") / label

    if HOST == LOGIN:
        # Share the benchmark's lock. Serial execution on login protects both observations.
        with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = s1.controller(ROOT, timeout=680)
    else:
        with worker_hook(predecessor, release, candidate, setup["idle_stack_sha256"]) as hook:
            result = s1.worker(ROOT) if plan["route"] == "noaa-s1" else s2.worker(HOST)
        result["worker_hook"] = hook
    result["f21_release"] = dict(manifest_sha256=plan["release_manifest_sha256"], **candidate)
    if darshan_artifacts:
        result["darshan_artifacts"] = darshan_artifacts
    result["platform"] = setup
    result["after"] = collect(HOST, request)
    return result


if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]
    print(json.dumps(run(), sort_keys=True))
