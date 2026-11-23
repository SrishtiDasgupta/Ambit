"""Execute one explicitly supplied OISST source per date under the assigned site profile."""

import json
import os
from pathlib import Path
import socket
import sys

sys.path[:0] = ["/contract", "/dependencies"]
import mount_probe
import profile
from profile_probe import proxy_check
import workflow


def main():
    cell, route, project_host, project_relative = sys.argv[1:]
    if route != "mixed":
        raise ValueError("explicit input operands are required")
    rank, ranks = int(os.environ["SLURM_PROCID"]), int(os.environ["SLURM_NTASKS"])
    manifest, work = Path("/contract/manifest.json"), Path("/work")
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
    try:
        if ((mode, revision, proxy) != (profile.flexcluster_egress_mode(cell), profile.FLEXCLUSTER_EGRESS_REVISION,
                                        profile.FLEXCLUSTER_EGRESS_PROXY)
                or aliases != (["/shared-project"] if policy.shared_project else [])
                or (shared is not None) != policy.shared_project or (shared is not None and "ro" not in shared["mode"])
                or "ro" not in stage["mode"] or "rw" not in by_target["/work"]["mode"]
                or Path("/job-inputs/stage-marker").read_text() != "job-staged\n"):
            raise ValueError("effective worker view or site egress mode disagrees with assignment")
        view["probe"] = proxy_check(proxy, policy.external_service, workflow.source_url(workflow.read_manifest(manifest)[0][0]))
    except Exception as exc:
        view["error"] = str(exc)
        raise
    finally:
        view["end"] = workflow.process_witness()
        workflow.write_json(work / f"view-{rank}.json", view)
    # The probe has ended. A worker actually reads or fetches its supplied
    # operand. In mixed mode the science kernel never falls back on a miss.
    sources = json.loads(Path("/input-plan.json").read_bytes())
    workflow.worker(manifest, work, route, rank, ranks, staged=Path("/job-inputs"),
                    shared=Path("/shared-project"), sources=sources, measure_inputs=True)


if __name__ == "__main__":
    main()
