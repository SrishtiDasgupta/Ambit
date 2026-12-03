"""Check launch metadata before running science, without active policy challenges."""

import json
import os
from pathlib import Path
import socket
import sys
import tempfile

sys.path[:0] = ["/contract", "/dependencies"]
import mount_probe
import profile
import workflow


CONTRACT = "ambit.measured-execution/v1"


def _publish(path, data):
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


def mount_gate(mounts, policy, project_relative):
    targets = {mount["target"]: mount for mount in mounts}
    stage, shared = targets["/job-inputs"], targets.get("/shared-project")
    aliases = mount_probe.project_aliases(mounts, stage, project_relative)
    if (aliases != (["/shared-project"] if policy.shared_project else [])
            or (shared is not None) != policy.shared_project
            or (shared is not None and "ro" not in shared["mode"])
            or "ro" not in stage["mode"] or "rw" not in targets["/work"]["mode"]):
        raise ValueError("required container mounts were not installed")
    return stage, shared, aliases


def publish(path, data):
    try:
        _publish(path, data)
    except OSError as exc:
        print(f"AMBIT observation unavailable for {path.name}: {exc}", file=sys.stderr)


def check_worker_view(cell, project_host, project_relative, work, rank, _unused_archive):
    identity = dict(profile=cell, job_id=os.environ["SLURM_JOB_ID"], step_id=os.environ["SLURM_STEP_ID"],
                    rank=rank, host=socket.gethostname(), execution_contract=CONTRACT)
    requested = (profile.flexcluster_egress_mode(cell), profile.FLEXCLUSTER_EGRESS_REVISION,
                 profile.FLEXCLUSTER_EGRESS_PROXY)
    mode, revision, proxy = (os.environ.get(key) for key in (
        "FLEXCLUSTER_AMBIT_EGRESS_MODE", "FLEXCLUSTER_AMBIT_EGRESS_REVISION", "HTTPS_PROXY"))
    site = dict(identity, mode=mode, revision=revision, actor="trusted-launch-payload")
    try:
        if (mode, revision, proxy) != requested:
            raise ValueError("required site egress launch metadata was not installed")
        raw = Path("/proc/self/mountinfo").read_text()
        mounts = tuple(mount_probe.mount_table(raw))
        stage, shared, aliases = mount_gate(mounts, profile.WORKER_EXECUTION_PROFILES[cell], project_relative)
    except (OSError, ValueError, KeyError) as exc:
        publish(work / f"site-launch-{rank}.json", dict(site, verdict="refused", reason=str(exc)))
        raise
    publish(work / f"site-launch-{rank}.json", dict(site, verdict="released"))
    try:
        sample = workflow.process_witness()
        view = dict(identity, begin=sample, end=sample, mode=mode, revision=revision, proxy=proxy,
                    actor="harness-metadata", mounts=raw, shared=shared, staged=stage,
                    project_aliases=aliases, project_host=project_host,
                    mount_namespace_inode=os.stat("/proc/self/ns/mnt").st_ino,
                    netns_inode=os.stat("/proc/self/ns/net").st_ino)
    except OSError as exc:
        print(f"AMBIT mount snapshot unavailable: {exc}", file=sys.stderr)
    else:
        publish(work / f"view-{rank}.json", view)
