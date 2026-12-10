"""Run a Darshan workload fixture through the frozen F2 scope launchers."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent
HOST = os.uname().nodename
LOGIN = "white-lion-login"
NODES = tuple(f"white-lion-node{n}" for n in range(6, 10))


def run() -> dict:
    from isc_f2_restoration_check import CONFIG_PIN, collect, sha
    from isc_scope_e1_live import OWNER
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
    if HOST != LOGIN:
        path = Path(plan["darshan_library"])
        if sha(path) != json.loads((ROOT / "darshan.json").read_bytes())["library"]["sha256"]:
            raise ValueError("worker Darshan library differs from the qualification")
    else:
        for name, pin in plan["inputs_sha256"].items():
            if sha(ROOT / name) != pin:
                raise ValueError("controller fixture input differs")
    native = request["release"]["native_artifacts_by_canary_host"]
    pins = native.get(HOST, native["white-lion-node1"])
    (ROOT / "pins.json").write_text(json.dumps(pins))
    (ROOT / "staged.json").write_text(json.dumps(dict(
        artifacts=pins, releases={"128-shared-default": setup["release"][0]["release_id"]})))
    poll = next(iter(setup["poll_artifacts"]["poll100.so"]))
    shutil.copyfile(poll, ROOT / "poll100.so")
    (ROOT / "cadence.json").write_text(json.dumps({"dns_adapter_sha256": sha(Path(poll))}))
    for artifact in ("observer.so", "runtime.pyz"):
        if sha(ROOT / artifact) != pins[artifact]:
            raise ValueError(f"{artifact} differs from F2")
    for launcher in ("isc_scope_e1_live.py", "isc_scope_s1_live.py", "isc_scope_s2_live.py"):
        if sha(ROOT / launcher) != request["release"]["launchers_sha256"][launcher]:
            raise ValueError(f"{launcher} differs from F2")
    if sha(ROOT / "isc_poll100.py") != request["release"]["poll_launcher_sha256"]:
        raise ValueError("F2 poll launcher differs")
    for lifecycle in (s1, s2):
        lifecycle.LABEL, lifecycle.CASE, lifecycle.NODES = label, case, NODES
        lifecycle.SPOOL = Path("/nfshome/user_srishti") / label
        lifecycle.GATES = Path("/nfshome/ambit-isc-admission") / label

    if HOST == LOGIN:
        # Share the benchmark's lock. Serial execution on login protects both observations.
        with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = s1.controller(ROOT, timeout=680)
    elif plan["route"] == "noaa-s1":
        result = s1.worker(ROOT)
    else:
        result = s2.worker(HOST)
    result["platform"] = setup
    result["after"] = collect(HOST, request)
    return result


if __name__ == "__main__":
    sys.path[:0] = [str(ROOT / "runtime.pyz"), str(ROOT)]
    print(json.dumps(run(), sort_keys=True))
