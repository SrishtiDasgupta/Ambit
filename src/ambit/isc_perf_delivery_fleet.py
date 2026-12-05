"""Install inactive, host-specific delivery release recipes from the measured node 4 build."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tarfile


def options(template: dict, host: str, cpu: int, mode: str) -> dict:
    if not re.fullmatch(r"white-lion-node(?:[1-9]|1[0-6])", host) or mode not in ("full", "default"):
        raise ValueError("unexpected compute host or profile")
    storage = dict(template["storage"])
    for key in ("spool", "archive"):
        path = Path(storage[key])
        if not path.name.endswith("-white-lion-node4"):
            raise ValueError("source is not the measured node 4 storage layout")
        storage[key] = str(path.with_name(path.name.removesuffix("white-lion-node4") + host))
    return dict(storage_policy=storage, recording_policy=dict(template["recording_policy"], cpu_affinity=[cpu]),
                maximum_seconds=template["maximum_seconds"], filesystem_capture_cgroup=template["filesystem_capture_cgroup"],
                filesystem_ring_capacity_bytes=template["filesystem_ring_capacity_bytes"],
                unix_socket_path_context=template.get("unix_socket_path_context", False),
                source_selection=None if mode == "full" else "benchmark-minus-transfer-v1")


def package(manifest: dict, target: Path) -> None:
    base = Path("/opt/ambit/slurm-observer") / manifest["release_id"]
    sys.path.insert(0, str(base / "runtime.pyz"))
    from src.ambit.slurm_observer_release import verify_release
    if verify_release(base) != manifest:
        raise ValueError("candidate differs from node 4 measurement")
    with tarfile.open(target, "x:gz") as archive:
        for name, pin in sorted(manifest["artifacts"].items()):
            payload = (base / name).read_bytes()
            if hashlib.sha256(payload).hexdigest() != pin:
                raise ValueError(f"{name} changed during packaging")
            item = tarfile.TarInfo(name)
            item.size, item.mode = len(payload), 0o400
            archive.addfile(item, io.BytesIO(payload))


def install(manifest: dict, incoming: Path, cpu: int) -> dict:
    host = os.uname().nodename
    if (str(cpu) != (Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list").read_text().strip())
            or cpu not in os.sched_getaffinity(0)):
        raise ValueError("chosen whole guest core unavailable")
    pins = manifest["artifacts"]
    with tarfile.open(incoming / "candidate.tar.gz", "r:gz") as archive:
        if sorted(archive.getnames()) != sorted(pins):
            raise ValueError("unexpected release artifact inventory")
        for item in archive:
            if not item.isfile() or Path(item.name).name != item.name or item.size > 67108864:
                raise ValueError("invalid candidate artifact")
            data = archive.extractfile(item).read()
            if hashlib.sha256(data).hexdigest() != pins[item.name]:
                raise ValueError("candidate artifact changed")
            with (incoming / item.name).open("xb") as file:
                file.write(data)
            (incoming / item.name).chmod(0o400)
    sys.path.insert(0, str(incoming / "runtime.pyz"))
    from src.ambit.slurm_observer_release import _BASE, build_release, verify_release, stage_release
    result = {}
    for mode in ("full", "default"):
        settings = options(manifest["capture_profile"], host, cpu, mode)
        wanted = build_release(pins, **settings)
        root = _BASE / wanted["release_id"]
        actual = verify_release(root) if root.exists() else stage_release(incoming, _BASE, pins, **settings)
        if actual != wanted or actual["activation"] != "disabled":
            raise ValueError("installed release disagrees with host recipe")
        result[mode] = actual
    return dict(host=host, cpu=cpu, releases=result, kernel=os.uname().release, activated=False,
                storage_exists={k:Path(v).is_dir() for k,v in settings["storage_policy"].items() if k in ("archive","spool")})


if __name__ == "__main__":
    template = json.loads(sys.argv[2])
    if sys.argv[1] == "package":
        package(template, Path(sys.argv[3]))
    else:
        print(json.dumps(install(template, Path(sys.argv[3]), int(sys.argv[4]))))
