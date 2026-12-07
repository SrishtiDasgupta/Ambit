"""Read one sealed per-cgroup transport without joining distinct producers."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile

from .observer_source_health import audit_native_sources
from .slurm_observer_capture import decode_capture_profile


@dataclass(frozen=True)
class ScopedReplay:
    path: Path
    job: str | None
    host: str
    members: dict[str, bytes]
    pins: dict[str, str]
    health: dict
    prefix: str = ""

    def evidence(self, member: str, **locator) -> dict:
        if member not in self.pins:
            raise ValueError(f"{member}: source not in sealed scope")
        prefix = "notices/" if member == "notices.jsonl" else "replay/"
        return dict(file=str(self.path), member=self.prefix + prefix + member, source_sha256=self.pins[member], **locator)


def pin(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read_transport(path: Path, *, expected_host: str, expected_job: str | None,
                   expected_transport_sha256: str, directory: str = "") -> ScopedReplay:
    if pin(path.read_bytes()) != expected_transport_sha256:
        raise ValueError("the independently retained transport pin differs")
    if directory and (PurePosixPath(directory).name != directory or directory in {".", ".."}):
        raise ValueError("invalid scope archive directory")
    prefix = directory + "/" if directory else ""
    values, pins = {}, {}
    with tarfile.open(path, "r:gz") as archive:
        manifests = [("replay", {"replay.json", "capture-profile.json", "capture-binding.json",
                                 "capture-terminal.json", "capture-storage-report.json"})]
        if expected_job is not None:
            manifests.append(("notices", {"notices.jsonl", "terminal.json"}))
        for component, required in manifests:
            directory = prefix + component
            manifest = archive.extractfile(f"{directory}/SHA256SUMS").read()
            listed = set()
            for line in manifest.decode().splitlines():
                digest, name = line.split("  ", 1)
                relative = PurePosixPath(name)
                if relative.is_absolute() or ".." in relative.parts or name in listed:
                    raise ValueError("invalid or duplicate sealed member")
                listed.add(name)
                item = archive.getmember(f"{directory}/{name}")
                if not item.isfile():
                    raise ValueError("sealed member must be a regular file")
                data = archive.extractfile(item).read()
                if pin(data) != digest:
                    raise ValueError("sealed member digest differs")
                key = "notice-terminal.json" if component == "notices" and name == "terminal.json" else name
                if key in values:
                    raise ValueError("sealed manifests overlap")
                values[key], pins[key] = data, digest
            if not required <= listed:
                raise ValueError("required scope metadata is absent")
    profile = decode_capture_profile(values["capture-profile.json"])
    binding = json.loads(values["capture-binding.json"])
    scope = profile["observed_cgroup"]
    expected_kind = "controller" if expected_job is None else "slurm-job"
    if (scope["host"] != expected_host or binding["source_host"] != expected_host or scope["kind"] != expected_kind
            or scope["boot_id"] != binding["boot_id"] or scope["cgroup_id"] != binding["target_cgroup_id"]
            or (expected_job is not None and scope["subject"] != expected_job)):
        raise ValueError("the sealed scope differs from the scheduler assignment")
    terminal = json.loads(values["capture-terminal.json"])
    if terminal["capture_lifecycle_complete"] is not True:
        raise ValueError("capture did not close")
    if expected_job is not None and not json.loads(values["notice-terminal.json"])["raw_journal_finalized"]:
        raise ValueError("native Slurm notices did not close")
    health = audit_native_sources(profile, binding, terminal, values)["sources"]
    return ScopedReplay(path, expected_job, expected_host, values, pins, health, prefix)
