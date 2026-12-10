"""Select the S3 case for the frozen F2 launchers without altering admission."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

root = Path(__file__).resolve().parent
match = re.fullmatch(r"scope-(ambit-worker-profiles-isc-s3[bcd]-scoped-(s3-0[1-5])-f2)", root.name)
if root.parent != Path("/var/tmp") or not match or os.geteuid() != 0:
    raise ValueError("unexpected operator fixture")
sys.path[:0] = [str(root / "runtime.pyz"), str(root)]
import isc_scope_s1_live as s1
import isc_scope_s2_live as s2
from isc_scope_e1_live import digest

label, case = match.groups()
for module in (s1, s2):
    module.LABEL, module.CASE = label, case
    module.SPOOL = Path("/nfshome/user_srishti") / label
    module.GATES = Path("/nfshome/ambit-isc-admission") / label
if os.uname().nodename == "white-lion-login":
    runtime = root / "runtime.pyz"
    with Path("/run/isc-hermes-login-burst.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = s1.controller(root, timeout=680, arguments=(str(runtime), digest(runtime)))
elif os.uname().nodename in s2.NODES:
    from isc_scope_e1_live import BASE, OWNER, STACK
    from session import replace_stack, write_new
    from src.ambit.slurm_observer_release import build_release, stage_release, verify_release
    from src.ambit.slurm_observer_deployment import read_active_stack, optional_stack

    host = os.uname().nodename
    installed = {
        "white-lion-node1": "00bd3aa4ed51af377987ee474d82ee0459598d336e370dbfbbb0416b2a662a6e",
        "white-lion-node2": "000b448b599b179e3510c5a03dfcd3be61b0b35d4ee8849c75081b4cec632412",
        "white-lion-node3": "046cd4cf58a1edbc511281ca270c063756996053e4140f385e5fa9f170cab478",
        "white-lion-node4": "009f9d1bdfb620ddf140a6d9e77e8487c984484a3c90c6760eb6a0fdde53ff1e",
    }
    idle_id = "ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab"
    predecessor = verify_release(BASE / installed[host])
    profile = predecessor["capture_profile"]
    args = dict(storage_policy=profile["storage"], recording_policy=profile["recording_policy"],
                filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                source_selection=profile["source_selection"], maximum_seconds=profile["maximum_seconds"],
                unix_socket_path_context=profile.get("unix_socket_path_context", False))
    pins = predecessor["artifacts"]
    idle_stack = read_active_stack(STACK, service_directory_owner=(128, 128))
    if (hashlib.sha256(idle_stack).hexdigest() != "6cac59e299702ed2a066857f4d46831acd42da29eda53a93a9d8f474245e9b91"
            or any(digest(BASE / idle_id / leaf) != pins[leaf] for leaf in ("runtime.pyz", "observer.so"))
            or any((OWNER / leaf).exists() for leaf in ("owner.json", "s"))):
        raise ValueError("idle worker hook differs or observer is active")
    recipe = build_release(pins, **args)
    target = BASE / recipe["release_id"]
    if not target.exists():
        stage_release(BASE / installed[host], BASE, pins, **args)
    ready_stack = verify_release(target)["plugstack"].encode()
    if ready_stack != optional_stack(target / "observer.so"):
        raise ValueError("predecessor has a non-idle job filter")
    if sys.argv[1:] == ["--check"]:
        print(json.dumps(dict(host=host, idle=idle_stack.decode(), old_recipe=predecessor["plugstack"],
                              verified_predecessor=target.name)))
        sys.exit(0)
    write_new(root / "idle-stack.backup", idle_stack, 0o400)
    replace_stack(STACK, idle_stack, ready_stack, service_owner=(128, 128))
    try:
        result = s2.worker(host)
    finally:
        replace_stack(STACK, ready_stack, idle_stack, service_owner=(128, 128))
    result["verified_predecessor"] = target.name
    result["restored_idle_hook"] = STACK.read_bytes() == idle_stack
else:
    raise ValueError("outside fixed assignment")
print(json.dumps(result, sort_keys=True))
