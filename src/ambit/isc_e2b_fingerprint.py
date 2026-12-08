"""Read the E2b platform and compare it with retained F2 witnesses."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else legacy_digest(stream)


def legacy_digest(stream) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(block)
    return digest.hexdigest()


def read_packages() -> dict[str, str]:
    text = subprocess.check_output(
        ["/usr/bin/dpkg-query", "-W", "-f", "${db:Status-Abbrev}\t${binary:Package}\t${Version}\n"],
        text=True,
    )
    return {package: version for state, package, version in (line.split("\t") for line in text.splitlines())
            if state.startswith("ii")}


def retained_f2_runtime(host: str) -> dict:
    root = Path("/var/tmp/isc-transit-f10/replay")
    manifest = root / "SHA256SUMS"
    relative = "filesystem/context.jsonl"
    if not manifest.is_file() or not (root / relative).is_file():
        return {}
    raw = root / relative
    pin = digest(raw)
    if f"{pin}  {relative}" not in manifest.read_text().splitlines():
        raise ValueError(f"{host}: retained F2 context digest mismatch")
    context = json.loads(raw.read_text().splitlines()[0])
    return {"context_sha256": pin, "context": context}


def current(staged: dict, release_sha256: str) -> dict:
    host = os.uname().nodename
    expected = staged["artifacts"]
    deployments = {
        mode: Path("/opt/ambit/slurm-observer") / staged["releases"][f"128-shared-{mode}"]
        for mode in ("default", "full")
    }
    active = Path("/opt/ambit/slurm-observer") / release_sha256
    artifacts = {}
    bpf = {}
    for mode, directory in deployments.items():
        overrides = {name: active / name for name in ("runtime.pyz", "observer.so")} if host != "white-lion-login" else {}
        artifacts[mode] = {name: digest(overrides.get(name, directory / name))
                           for name in expected if name not in ("runtime.pyz", "observer.so") or overrides}
        bpf[mode] = {name: value for name, value in artifacts[mode].items() if name.endswith("_bpf")}
    url = "http://169.254.169.254/openstack/latest/meta_data.json"
    with urllib.request.urlopen(url, timeout=5) as reply:
        metadata = json.load(reply)
    return dict(host=host, kernel=os.uname().release, boot_id=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                btf_sha256=digest(Path("/sys/kernel/btf/vmlinux")), bpf_object_sha256=bpf,
                artifacts_sha256=artifacts, packages=read_packages(), server_id=metadata["uuid"],
                vcpus=len(os.sched_getaffinity(0)), slurm_conf_sha256=digest(Path("/etc/slurm/slurm.conf")),
                f2_runtime_context=retained_f2_runtime(host))


if __name__ == "__main__":
    print(json.dumps(current(json.load(sys.stdin), sys.argv[1]), sort_keys=True))
