"""Apply the 100 ms observer cadence to the pinned runtime's native children."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

TOOLS = Path(__file__).resolve().parent
ADAPTER = TOOLS / "poll100.so"
ROLES = ("process_collector", "successful_exec_collector", "filesystem_collector",
         "network_dns_collector", "network_connect_shutdown_collector", "network_lifecycle_transfer_collector")


def collector_launch(command, role, env, adapter):
    argv = list(command)
    child_env = dict(env)
    if role == "filesystem_collector":
        argv[6] = "100000"
    if role in ("process_collector", "successful_exec_collector"):
        option = "--drain-interval-us" if role == "process_collector" else "--poll-ms"
        argv[argv.index(option)+1] = "100000" if role == "process_collector" else "100"
    if role == "network_dns_collector":
        child_env["LD_PRELOAD"] = str(adapter)
    return argv, child_env


def wrap(capture, profile, adapter=ADAPTER):
    roles = {str(profile[key]): key for key in ROLES}
    original = capture.subprocess.Popen
    def popen(argv, *args, **kwargs):
        role = roles.get(str(argv[0]))
        if role:
            argv, kwargs["env"] = collector_launch(argv, role, kwargs["env"], adapter)
        return original(argv, *args, **kwargs)
    capture.subprocess.Popen = popen
    return original


def witness(collectors):
    settings = {}
    arguments = {"process": ("--drain-interval-us", "100000"), "success": ("--poll-ms", "100")}
    for role, record in collectors.items():
        proc = Path("/proc") / str(record["pid"])
        argv = (proc/"cmdline").read_bytes().rstrip(b"\0").decode().split("\0")
        if role in arguments:
            option, expected = arguments[role]
            if argv[argv.index(option)+1] != expected:
                raise ValueError(f"{role}: wrong timeout")
        elif role == "filesystem" and argv[6] != "100000":
            raise ValueError("filesystem: wrong timeout")
        elif role == "network-dns" and not any(line.endswith(" "+str(ADAPTER))
                                               for line in (proc/"maps").read_text().splitlines()):
            raise ValueError("DNS poll adapter is absent")
        settings[role] = 100
    return dict(nominal_milliseconds=settings, launcher_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                dns_adapter_sha256=hashlib.sha256(ADAPTER.read_bytes()).hexdigest())


if __name__ == "__main__":
    # Keep the actual capture owner and recorder subprocesses unchanged.
    sys.path.insert(0,sys.argv.pop(1))
    from src.ambit import slurm_observer_capture as capture
    profile_path = Path(sys.argv[sys.argv.index("--profile")+1])
    profile = json.loads(profile_path.read_bytes())
    original = wrap(capture, profile)
    try:
        raise SystemExit(capture.main(sys.argv[1:]))
    finally:
        subprocess.Popen = original
