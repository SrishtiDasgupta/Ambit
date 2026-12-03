"""Bind an explicitly selected observer release to trusted campaign inputs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from .noaa_fixed_b_qualification import BUILD, CANDIDATE, HISTORICAL, HOSTS, pin, verify_delta


CANDIDATE_STAGE = "obs-stage-20261123-noaa-b-001"
PATHNAME_STAGE = "obs-stage-20261125-fs-path-002"
COMBINED_STAGE = "obs-stage-20261125-traj-combined-001"
PATHNAME_LOGIN_COLLECTOR = "9606743fdc5ac4a7c6fc7d1e41fc9f32e32340bf4351ee79719a6bb2440e4b6d"
PATHNAME_ARTIFACTS = {
    "filesystem_collector": "548e02ad3e158014ae4996cbdd067cae88aafb0fa1005255254cbf3dd15012ad",
    "filesystem_bpf": "b352fb02fb9a4d21c06c7d760ad26a0beaff42fe3f2d3f097e670490aaddabbf",
}
SCHEMA = "ambit.campaign-observer-release/v1"


def require_common_stage(slots: list[dict]) -> None:
    stages = {slot["binding"]["stage"] for slot in slots if "binding" in slot}
    if stages.intersection({CANDIDATE_STAGE, PATHNAME_STAGE, COMBINED_STAGE}) and len(stages) != 1:
        raise ValueError("the candidate comparison must use one observer stage")


def selection(root: Path, plan: dict) -> dict:
    """Bind the selected artifact replacement and all preserved capture settings."""
    hosts = plan["hosts"]
    predecessors = plan["qualification_predecessors"]
    stage = plan["stage"]
    if (stage not in (CANDIDATE_STAGE, PATHNAME_STAGE, COMBINED_STAGE) or not hosts or not set(hosts) <= set(HOSTS)
            or hosts.keys() != predecessors.keys()):
        raise ValueError("invalid campaign observer scope")
    bound = {}
    artifacts = CANDIDATE.copy() if stage != PATHNAME_STAGE else {}
    if stage != CANDIDATE_STAGE:
        artifacts["filesystem_bpf"] = PATHNAME_ARTIFACTS["filesystem_bpf"]
    build = {CANDIDATE_STAGE: BUILD, PATHNAME_STAGE: "filesystem-input-path-20261123-003",
             COMBINED_STAGE: "trajectory-seqpacket-pathname-v1"}[stage]
    for host, requirements in sorted(hosts.items()):
        session = predecessors[host]
        if not re.fullmatch(r"obs-live-worker-profiles-[a-z0-9-]{1,20}", session):
            raise ValueError("invalid predecessor observer session")
        old_path = root / f"{HISTORICAL}-{host}.json"
        new_path = root / f"{stage}-{host}.json"
        receipt_path = root / f"{session}-{host}.json"
        old, new, receipt = (json.loads(path.read_bytes()) for path in (old_path, new_path, receipt_path))
        replacements = artifacts
        if stage != CANDIDATE_STAGE:
            collector = PATHNAME_LOGIN_COLLECTOR if host == HOSTS[0] else PATHNAME_ARTIFACTS["filesystem_collector"]
            if stage == PATHNAME_STAGE:
                # Restoration uses the original runtime and the same reader on all hosts.
                artifacts.setdefault("runtime.pyz", old["artifacts"]["runtime.pyz"])
                if artifacts["runtime.pyz"] != old["artifacts"]["runtime.pyz"]:
                    raise ValueError("pathname capture requires a common predecessor runtime")
            replacements = dict(artifacts, filesystem_collector=collector)
        verify_delta(old, new, host, replacements=replacements)
        if ((requirements["release"], requirements["scope"], requirements["manifest_sha256"])
                != (new["release_id"], new["capture_profile"]["filesystem_capture_cgroup"], pin(new_path))):
            raise ValueError(f"{host}: candidate differs from the campaign plan")
        if ((receipt["host"], receipt["session_id"], receipt["release_id"]) != (host, session, old["release_id"])
                or receipt["all_hosts_activated"] is not True or receipt["activation"]["rc"] != 0):
            raise ValueError(f"{host}: predecessor activation differs")
        bound[host] = dict(release=new["release_id"], manifest_sha256=pin(new_path),
                           previous_release=old["release_id"], previous_manifest_sha256=pin(old_path),
                           previous_session=session, previous_activation_sha256=pin(receipt_path))
        if stage != CANDIDATE_STAGE:
            bound[host]["filesystem_collector_sha256"] = replacements["filesystem_collector"]
    return dict(schema=SCHEMA, build=build, stage=stage, previous_stage=HISTORICAL,
                artifacts=artifacts, hosts=bound)


def select(root: Path, plan: dict) -> dict | None:
    """Recheck pinned staged receipts before preview or activation."""
    expected = plan.get("observer_release")
    if expected is None:
        if plan["stage"] in (CANDIDATE_STAGE, PATHNAME_STAGE, COMBINED_STAGE):
            raise ValueError("candidate requires an explicit observer release")
        return None
    resolved = selection(root, plan)
    if expected != resolved:
        raise ValueError("campaign observer release binding changed")
    return resolved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    print(json.dumps(select(args.plan.parent.parent, json.loads(args.plan.read_bytes())), sort_keys=True))
