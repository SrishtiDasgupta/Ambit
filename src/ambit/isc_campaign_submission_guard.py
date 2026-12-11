"""Reject unsafe propagation of a witnessed in-job Slurm submission."""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import PurePosixPath


def batch_origin(submitter: dict, operations: list[dict]) -> dict:
    """Trace the submitting user's forks to the batch script created by root slurmstepd."""
    host, boot, job = (submitter[key] for key in ("host", "boot", "job"))
    uid, leaf = submitter.get("uid"), submitter.get("cgroup")
    records = defaultdict(list)
    for row in operations:
        if (row["host"], row["boot"], row["job"]) == (host, boot, job) and row["at"] <= submitter["at"]:
            records[row["pid"]].append(row)
    pid, at = submitter["pid"], submitter["at"]
    seen, witness = set(), []
    def result(ok, reason):
        return dict(verified=ok, reason=reason, last_pid=pid, evidence=witness)
    if not submitter.get("lineage_clean") or not uid or not leaf:
        return result(False, "incomplete lineage source or submitter identity")
    script = f"/var/spool/slurmd/job{job}/slurm_script"
    ssh_names = {"sshd", "sshd-session", "sshd-auth"}
    while pid > 0 and pid not in seen:
        seen.add(pid)
        active = [r for r in records[pid] if r["at"] <= at]
        births = [r for r in active if r["operation"] == "fork"]
        birth = max(births, key=lambda r:r["at"], default=None)
        if not birth:
            return result(False, "missing parent birth")
        life = [r for r in active if r["at"] >= birth["at"]]
        images = [r for r in life if r["operation"] == "exec"]
        if any(r["operation"] == "exit" for r in life):
            return result(False, "ended process lifetime")
        if any(r.get("uid") != uid or PurePosixPath(r["filename"]).name in ssh_names for r in images):
            return result(False, "foreign UID or SSH ancestor")
        witness.append(birth["evidence"])
        creator = birth.get("creator_comm")
        if birth.get("creator_uid") == 0:
            scripts = [r for r in images if r["filename"] == script and r.get("cgroup") == leaf]
            if creator == "slurmstepd" and len(scripts) == 1:
                witness.append(scripts[0]["evidence"])
                return result(True, "root slurmstepd forked batch script in submitter leaf")
            return result(False, "root fork lacks matching batch script")
        if birth.get("creator_uid") != uid or creator in ssh_names:
            return result(False, "foreign UID or SSH fork parent")
        pid, at = birth["creator_pid"], birth["at"]
    return result(False, "no verified batch manager")


def _epoch_ns(stamp: str | None) -> int | None:
    try:
        instant = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        return None
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return int(instant.timestamp()) * 1_000_000_000


def outside_launches(job: dict, operations: list[dict]) -> list[dict] | None:
    """Use inclusive scheduler seconds and the exec's cross-host wall-clock bounds."""
    start, end = _epoch_ns(job.get("start")), _epoch_ns(job.get("end"))
    if start is None or end is None or end < start:
        return None
    hits = []
    for row in operations:
        if (row["operation"] != "exec" or row["job"] == job["job"]
                or PurePosixPath(row["filename"]).name not in {"srun","salloc","sattach"}):
            continue
        lo, hi = row.get("realtime_min_ns"), row.get("realtime_max_ns")
        if hi is not None and hi < start:
            continue
        if lo is not None and lo >= end + 1_000_000_000:
            continue
        hits.append(dict(host=row["host"], job=row["job"], filename=row["filename"], evidence=row["evidence"]))
    return hits
