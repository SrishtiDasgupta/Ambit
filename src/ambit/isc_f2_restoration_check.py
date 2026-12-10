"""Read-only live check of deployed F2 recipes and idle observer state."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

BASE = Path("/opt/ambit/slurm-observer")
TOOLS = ("/var/tmp/isc-e3-scaling-tools-v01", "/var/tmp/isc-e3-open-tools-v01",
         "/var/tmp/isc-e2b-208-tools-v07", "/var/tmp/isc-e3-canary02")
BUNDLE_FILES = {"poll100.so": "dns_poll_adapter_sha256", "isc_poll100.py": "poll_launcher_sha256"}
CONFIG_PIN = "23e0feb316236c60d43b30253e7759953d95f899b8b4d396b2409731652cddd2"


def sha(path):
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        return sha256(stream.read()).hexdigest()


def collect(host, config):
    expected = config["release"]
    scope = config["expected"][host]
    if socket.gethostname() != host or os.geteuid() != 0:
        raise ValueError("unexpected host or observer privilege")
    canonical = sha256(json.dumps(expected["configuration"], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if canonical != CONFIG_PIN:
        raise ValueError("frozen configuration SHA-256 disagrees")
    spank = Path("/etc/slurm/plugstack.conf")
    slurm = Path("/etc/slurm/slurm.conf")
    slurm_hash, stack_hash = sha(slurm), sha(spank)
    flags = [line.partition("=")[2].strip().split(",") for line in slurm.read_text().splitlines()
             if re.match(r"^\s*PrologFlags\s*=", line)] if slurm.is_file() else []
    process = subprocess.check_output(["/bin/ps", "-eo", "pid,comm"], text=True, timeout=10)
    running = [line.strip() for line in process.splitlines() if re.search(
        r"(?:ambit-observer|filesystem_open|successful_exec|network_socket|network_dns|process_lifecyc)", line)]
    endpoints = [str(path) for path in (Path("/run/ambit-slurm-observer/s"),
                 Path("/run/ambit-slurm-observer/owner.json")) if path.exists()]
    candidates = []
    objects = expected["native_artifacts_by_canary_host"]
    wanted = objects.get(host, objects["white-lion-node1"])
    for manifest in sorted(BASE.glob("*/release.json")):
        try:
            release = json.loads(manifest.read_bytes())
        except (OSError, ValueError):
            continue
        profile = release.get("capture_profile") or {}
        policy = profile.get("recording_policy") or {}
        affinity = policy.get("cpu_affinity")
        if (release.get("artifacts") != wanted or profile.get("filesystem_ring_capacity_bytes") != 134217728
                or profile.get("source_selection") != "benchmark-minus-transfer-v1"
                or policy.get("filesystem_output_mode") != "native-async-v0.1"
                or not isinstance(affinity, list) or set(affinity) != set(range(os.cpu_count()))):
            continue
        actual = {name: sha(manifest.parent / name) for name in wanted}
        if actual == wanted:
            candidates.append(dict(release_id=manifest.parent.name, manifest_sha256=sha(manifest), shared_affinity=affinity))
            break
    tools = {}
    paths = (*TOOLS, *sorted(str(path) for path in Path("/var/tmp").glob("isc-*") if path.is_dir()))
    for name, field in BUNDLE_FILES.items():
        paths_with_digest = {str(Path(path) / name): sha(Path(path) / name) for path in dict.fromkeys(paths)
                             if (Path(path) / name).is_file()}
        tools[name] = {path: value for path, value in paths_with_digest.items() if value == expected[field]}
    launch_name = "isc_scope_e1_live.py"
    launchers = [str(Path(path) / launch_name) for path in dict.fromkeys(paths)
                 if sha(Path(path) / launch_name) == expected["launchers_sha256"][launch_name]]
    checks = dict(default_bundle=bool(candidates), idle_hook=stack_hash == scope["stack_sha256"],
                  contain=any("Contain" in flag for flag in flags),
                  qualified_slurm=slurm_hash == scope["slurm_sha256"],
                  polling=all(tools.values()), frozen_admission_and_priority_launcher=bool(launchers),
                  no_live_observer=not running and not endpoints)
    return dict(host=host, assessed_as=scope["role"], checks=checks,
                restored_configuration_sha256=canonical if all(checks.values()) else None,
                slurm_conf_sha256=slurm_hash, prolog_flags=flags, idle_stack_sha256=stack_hash,
                release=candidates, poll_artifacts=tools, frozen_launchers=launchers,
                observer_processes=running, observer_endpoints=endpoints)


if __name__ == "__main__":
    print(json.dumps(collect(sys.argv[1], json.load(sys.stdin)), sort_keys=True))
