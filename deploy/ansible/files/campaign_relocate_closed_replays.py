"""Copy a closed derived replay archive to NFS, verify it, and reclaim the cache."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys

ROOT = Path("/var/lib/ambit/observer-sessions")
SHARED = Path("/nfshome")
NAME = re.compile(r"obs-replay-[a-z0-9-]{1,100}")


def require_idle():
    if any(os.path.lexists("/run/ambit-slurm-observer/" + name) for name in ("owner.json", "s")):
        raise RuntimeError("observer session active")
    queue = subprocess.check_output(["/usr/bin/squeue", "--noheader", "--format=%i"]).strip()
    if queue:
        raise RuntimeError("scheduler queue active")


def available(path):
    fs = os.statvfs(path)
    return fs.f_bavail * fs.f_frsize


def sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def inventory(directory):
    records = {}
    for path in [directory, *sorted(directory.rglob("*"))]:
        info = path.lstat()
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError(f"unsupported replay cache entry {path}")
        record = dict(mode=info.st_mode, uid=info.st_uid, gid=info.st_gid)
        if stat.S_ISREG(info.st_mode):
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            record.update(size=info.st_size, sha256=digest.hexdigest())
        records[str(path.relative_to(directory))] = record
    return records


def relocate(epoch, mode):
    if os.geteuid() != 0 or not re.fullmatch(r"[0-9]{8}-[0-9]{3}", epoch) or mode not in ("preview", "apply"):
        raise ValueError("invalid relocation context")
    host = socket.gethostname()
    if host not in {"white-lion-login", *(f"white-lion-node{i}" for i in range(4, 8))}:
        raise ValueError("host outside relocation scope")
    if ROOT.stat().st_dev == SHARED.stat().st_dev:
        raise ValueError("no separate destination filesystem")
    require_idle()
    before = available(ROOT)
    destination = SHARED / f"ambit-campaign-replay-vault-{epoch}-{host}"
    selected, skipped = {}, {}
    for directory in sorted(ROOT.iterdir()):
        if not NAME.fullmatch(directory.name) or directory.is_symlink() or not directory.is_dir():
            continue
        terminal = directory / "capture-terminal.json"
        manifest = directory / "SHA256SUMS"
        if not terminal.is_file() or not manifest.is_file():
            skipped[directory.name] = "missing reconstruction terminal or checksum manifest"
            continue
        try:
            data = json.loads(terminal.read_bytes())
        except (OSError, ValueError) as error:
            skipped[directory.name] = str(error)
            continue
        if not data.get("raw_sources_finalized") or data.get("source_host") != host:
            skipped[directory.name] = "source was not finalized on this host"
            continue
        selected[directory.name] = sum(p.lstat().st_blocks * 512 for p in directory.rglob("*"))
    moved = []
    if mode == "apply" and selected:
        if available(SHARED) <= sum(selected.values()):
            raise ValueError("NFS has insufficient room for preserved replays")
        os.umask(0o077)
        destination.mkdir(mode=0o700)
        for name in selected:
            original, preserved = ROOT / name, destination / name
            expected = inventory(original)
            shutil.copytree(original, preserved)
            for relative, record in expected.items():
                path = preserved / relative
                os.chown(path, record["uid"], record["gid"])
                path.chmod(stat.S_IMODE(record["mode"]))
                if "sha256" in record:
                    with path.open("rb") as stream:
                        os.fsync(stream.fileno())
            if inventory(preserved) != expected or inventory(original) != expected:
                raise RuntimeError(f"replay changed during preservation: {name}")
            for relative, record in reversed(list(expected.items())):
                if stat.S_ISDIR(record["mode"]):
                    sync_directory(preserved / relative)
            with (destination / (name + ".sha256.json")).open("x") as stream:
                json.dump(expected, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            sync_directory(destination)
            sync_directory(SHARED)
            require_idle()
            shutil.rmtree(original)
            moved.append(name)
    print(json.dumps(dict(host=host, available_before=before, available_after=available(ROOT),
                          destination=str(destination), selected=selected, skipped=skipped, moved=moved), sort_keys=True))


if __name__ == "__main__":
    relocate(*sys.argv[1:])
