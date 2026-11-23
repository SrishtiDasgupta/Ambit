"""Witness the effective mount and named archive policy before the scientific operation."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile

sys.path[:0] = ["/contract", "/dependencies"]
import mount_probe
import profile
from profile_probe import proxy_check
import workflow


def publish(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w") as stream:
        json.dump(data, stream, sort_keys=True)
        stream.flush()
        os.fsync(stream.fileno())
        os.link(stream.name, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)


def check_worker_view(cell, project_host, project_relative, work, rank, probe_url):
    policy = profile.WORKER_EXECUTION_PROFILES[cell]
    start = workflow.process_witness()
    raw = Path("/proc/self/mountinfo").read_text()
    mounts = tuple(mount_probe.mount_table(raw))
    by_target = {mount["target"]: mount for mount in mounts}
    stage, shared = by_target["/job-inputs"], by_target.get("/shared-project")
    mode = os.environ.get("FLEXCLUSTER_AMBIT_EGRESS_MODE")
    revision = os.environ.get("FLEXCLUSTER_AMBIT_EGRESS_REVISION")
    proxy = os.environ.get("HTTPS_PROXY")
    aliases = mount_probe.project_aliases(mounts, stage, project_relative)
    view = dict(rank=rank, host=socket.gethostname(), begin=start, mode=mode, revision=revision,
                proxy=proxy, mounts=raw, shared=shared, staged=stage, project_aliases=aliases,
                project_host=project_host, mount_namespace_inode=os.stat("/proc/self/ns/mnt").st_ino,
                netns_inode=os.stat("/proc/self/ns/net").st_ino)
    identity = dict(profile=cell, job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
                    rank=rank, host=socket.gethostname())
    try:
        if ((mode, revision, proxy) != (profile.flexcluster_egress_mode(cell), profile.FLEXCLUSTER_EGRESS_REVISION,
                                        profile.FLEXCLUSTER_EGRESS_PROXY)
                or aliases != (["/shared-project"] if policy.shared_project else [])
                or (shared is not None) != policy.shared_project or (shared is not None and "ro" not in shared["mode"])
                or "ro" not in stage["mode"] or "rw" not in by_target["/work"]["mode"]
                or Path("/job-inputs/stage-marker").read_text() != "job-staged\n"):
            raise ValueError("effective worker view or site egress mode disagrees with assignment")
        view["probe"] = proxy_check(proxy, policy.external_service, probe_url)
    except Exception as exc:
        view["error"] = str(exc)
        raise
    finally:
        view["end"] = workflow.process_witness()
        publish(work / f"enforcement-{rank}.json", dict(**identity, verified="probe" in view and "error" not in view,
                mode=mode, revision=revision, probe=view.get("probe"), witness=view["end"]))
        publish(work / f"view-{rank}.json", view)
