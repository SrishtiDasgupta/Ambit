"""Stage the campaign capture with its pinned channels and optional NFS artifacts."""
from pathlib import Path
import shutil

from .slurm_observer_release import stage_release


def stage_campaign_capture(incoming: Path, parent: Path, pins: dict, profile: dict,
                           storage: dict, extension: dict | None = None) -> dict:
    pins = dict(pins)
    if extension is not None:
        if extension.get("mount") != "/nfshome" or set(extension["artifacts"]) != {"filesystem_bpf", "filesystem_collector"}:
            raise ValueError("Invalid campaign NFS capture selection")
        for role, item in extension["artifacts"].items():
            shutil.copyfile(item["path"], incoming / role)
            pins[role] = item["sha256"]
    return stage_release(incoming, parent, pins, storage_policy=storage,
                         recording_policy=profile["recording_policy"],
                         filesystem_ring_capacity_bytes=profile["filesystem_ring_capacity_bytes"],
                         source_selection=profile["source_selection"],
                         maximum_seconds=profile["maximum_seconds"],
                         unix_socket_path_context=profile.get("unix_socket_path_context", False),
                         nfs_handle_mount=extension["mount"] if extension else None)
