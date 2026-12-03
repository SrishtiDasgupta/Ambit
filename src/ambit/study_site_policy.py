"""Join sealed site attachment, scheduler and ranked mount evidence."""

import argparse
import json
from pathlib import Path
import re

from .attributed_journal import ordinary_records
from .attributed_operations import digest, ref
from .hermes_scheduler_revision import MEASURED_EXECUTION, rank_launch_metadata
from .hermes_science_replay import trial_cost
from .worker_execution_profiles import FLEXCLUSTER_EGRESS_REVISION, flexcluster_egress_mode


def matching_attachment(records: list, job: str, step: str, mode: str) -> int | None:
    matches = [i for i, row in enumerate(records) if (row.get("job"), row.get("step")) == (job, step)]
    expected = f"/sys/fs/cgroup/system.slice/slurmstepd.scope/job_{job}/step_{step}/user"
    if len(matches) == 1:
        index, = matches
        row = records[index]
        if (row.get("mode"), row.get("cgroup")) == (mode, expected):
            return index
    return None


def accepted(members: dict) -> dict:
    jobs = {}
    for name, raw in members.items():
        if name.endswith("/slurm/accepted.json"):
            row = json.loads(raw)
            job = row["job_id"]
            if not re.fullmatch(r"[1-9][0-9]*", job) or row["state"] != "accepted" or job in jobs:
                raise ValueError("invalid or duplicate Slurm acceptance")
            jobs[job] = name.removesuffix("slurm/accepted.json")
    return jobs


def derive(root: Path, run: str, plan: dict, inventory: dict, boundary: str | None) -> dict:
    profile = plan["profile"] if "profile" in plan else plan["agent_assignment"]["profile"]
    result = {"status": "unresolved", "sources": [], "reasons": [], "jobs": {}}
    archive = f"{run}/agent-records.tar.gz"
    if archive not in inventory:
        result["reasons"].append("ordinary archive is unavailable")
        return result
    _, members = ordinary_records(root / run, "agent")
    jobs = accepted(members)
    cost = trial_cost(members)
    if not jobs:
        if ("journal/trial-end.json" in members and not cost["unresolved_submissions"]
                and not cost["confirmed_job_ids"]):
            result.update(status="no_workers", sources=[ref(archive, member="journal/trial-end.json")])
        else:
            result["reasons"].append("worker population is unknown")
        return result
    if set(jobs) != set(cost["confirmed_job_ids"]) or cost["unresolved_submissions"]:
        result["reasons"].append("acceptance inventory is incomplete")
    calibration = plan["calibration"]
    calibration_prefix = f"policy-calibration-{calibration['id']}"
    for suffix, key in (("-stdout", "transcript_sha256"), ("-submission.json", "submission_sha256")):
        name = calibration_prefix + suffix
        if inventory.get(name) != calibration[key]:
            result["reasons"].append(f"calibration receipt unavailable: {name}")
        else:
            result["sources"].append(ref(name))
    if calibration["revision"] != FLEXCLUSTER_EGRESS_REVISION:
        result["reasons"].append("calibration revision differs")
    hosts = sorted(plan["hosts"].keys() - {"white-lion-login"})
    nodelist = {("white-lion-node4",): "white-lion-node4",
                tuple(f"white-lion-node{i}" for i in range(4, 8)): "white-lion-node[4-7]"}.get(tuple(hosts))
    ranks = calibration["rank_count"]
    if not nodelist or ranks != (1 if len(hosts) == 1 else 8):
        raise ValueError("unsupported measured policy placement")

    def read(name):
        return json.loads((root / name).read_bytes()) if name in inventory else {}

    for job, base in sorted(jobs.items()):
        acct_name = base + "slurm/accounting.json"
        acct = json.loads(members.get(acct_name, b"{}"))
        expected_steps = [line.split("|") for line in acct.get("stdout", "").splitlines()
                          if re.fullmatch(rf"{job}\.[0-9]+", line.partition("|")[0])]
        details = {"reasons": [], "sources": [ref(archive, member=base + "slurm/accepted.json")]}
        result["jobs"][job] = details
        if (acct.get("rc") != 0 or len(expected_steps) != 1 or len(expected_steps[0]) < 5
                or [expected_steps[0][i] for i in (0, 3, 4)] != [job + ".0", str(ranks), nodelist]):
            details["reasons"].append("scheduler step placement is unavailable or differs")
            continue
        details["sources"].append(ref(archive, "/stdout", acct_name))
        launch_name = base + "slurm/launch.json"
        launch = json.loads(members.get(launch_name, b"{}"))
        mode = flexcluster_egress_mode(profile)
        binds = launch.get("binds", [])
        staging = [value.removesuffix(":/job-inputs:ro") for value in binds if value.endswith(":/job-inputs:ro")]
        project = [value.removesuffix(":/shared-project:ro") for value in binds if value.endswith(":/shared-project:ro")]
        if ((launch.get("profile"), launch.get("mode")) != (profile, mode)
                or len(staging) != 1 or len(project) != (1 if profile in "AB" else 0)):
            details["reasons"].append("worker mount configuration differs or is missing")
            continue
        details["sources"].append(ref(archive, member=launch_name))
        for host_index, host in enumerate(hosts):
            site_name = (f"policy-separation-{boundary}-{host}.json" if boundary else
                         f"{run}/site-attachment-{host}.json")
            baseline = f"policy-separation-002-{host}.json"
            native_name = f"{run}/sealed-inputs/{host}.json"
            site, previous, native = (read(name) for name in (site_name, baseline, native_name))
            binding = native.get("audit", {}).get("binding", {})
            boot = binding.get("boot_id")
            if (not boot or binding.get("source_host") != host or site.get("host") != host
                    or site.get("boot_id") != boot or previous.get("host") != host
                    or previous.get("assets") != site.get("assets")
                    or inventory.get(baseline) != calibration["site_inventory_sha256"][host]):
                details["reasons"].append(f"trusted host, boot or calibrated assets unavailable on {host}")
                continue
            match = matching_attachment(site.get("attachments", []), job, "0", mode)
            if match is None:
                details["reasons"].append(f"missing or conflicting trusted attachment on {host}")
                continue
            details["sources"].extend([ref(site_name, f"/attachments/{match}"), ref(baseline),
                                       ref(native_name, "/audit/binding")])
            for rank in (range(1) if ranks == 1 else range(2 * host_index, 2 * host_index + 2)):
                view_name, gate_name = (f"{base}work/{stem}-{rank}.json" for stem in ("view", "site-launch"))
                view, gate = (json.loads(members.get(name, b"{}")) for name in (view_name, gate_name))
                staged_source = (view.get("staged") or {}).get("source", "")
                project_source = (view.get("shared") or {}).get("source", "")
                if (not rank_launch_metadata(view, gate, job, profile, rank, host)
                        or view.get("begin", {}).get("boot_id") != boot
                        or not staged_source.endswith(staging[0])
                        or (project and (view.get("project_host") != project[0] or not project_source.endswith(project[0])))
                        or not view.get("mount_namespace_inode")):
                    details["reasons"].append(f"rank {rank} mount evidence unavailable or differs")
                else:
                    details["sources"].extend([ref(archive, member=view_name), ref(archive, member=gate_name)])
    if not result["reasons"] and all(not job["reasons"] for job in result["jobs"].values()):
        result["status"] = "verified"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    if (args.root / "agent-records.tar.gz").is_file():
        _, members = ordinary_records(args.root, "agent")
        print(json.dumps(sorted(accepted(members))))
    else:
        print("[]")
