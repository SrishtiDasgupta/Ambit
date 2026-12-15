"""Cross-trial Slurm job identity, in the White Lion scheduler's time zone (UTC)."""
from datetime import datetime, timezone


def utc_stamp(raw: str) -> str:
    stamp = datetime.fromisoformat(raw)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat()


def job_vertex(cluster: str, job: str, times: list[str], snapshots=()) -> dict | None:
    try:
        stamps = sorted({utc_stamp(raw) for raw in times if raw not in (None, "", "Unknown", "None", "N/A")})
    except (ValueError, TypeError, OverflowError):
        return None
    if not stamps:
        return None
    key = dict(cluster=cluster, job_id=job, submit_time=stamps[0])
    fields = ("job", "host", "alloc_sid", "uid", "command", "workdir")
    if len(stamps) == 1:
        for field in (*fields, "restarts"):
            values = {row[field] for row in snapshots if row.get(field) is not None}
            if len(values) > 1:
                return None
        return key
    counters = {}
    origins = set()
    for row in snapshots:
        identity = tuple(row.get(field) for field in fields)
        counter = row.get("restarts")
        if None in identity or identity[0] != job or type(counter) is not int:
            return None
        origins.add(identity)
        try:
            stamp = utc_stamp(row["submit_time"])
        except (KeyError, ValueError, TypeError, OverflowError):
            return None
        if counters.setdefault(stamp, counter) != counter:
            return None
    if len(origins) != 1 or set(counters) != set(stamps):
        return None
    if [counters[s] for s in stamps] != list(range(len(stamps))):
        return None
    return dict(key, restart_history=[dict(submit_time=s, restarts=counters[s]) for s in stamps])


def job_graph(jobs: list[dict], owners: dict, operations: list[dict]) -> dict:
    by_job = {row["job"]: row["job_key"] for row in jobs if row.get("job_key")}
    steps = sorted({(op["job"],str(op["step"])) for op in operations
                    if op.get("job") in by_job and op.get("step") is not None})
    return dict(jobs=list(by_job.values()), steps=[dict(job_key=by_job[job],step=step) for job,step in steps],
                owners=[dict(job_key=by_job[job],call=call) for job,calls in sorted(owners.items())
                        if job in by_job for call in calls],
                unverified=[row["job"] for row in jobs if not row.get("job_key")])


def scoped_receipts(receipts: list[dict], jobs: list[dict]) -> list[dict]:
    """Bind the receipt's scheduler snapshot to the same submission as accounting."""
    import re
    keys = {row["job"]: row.get("job_key") for row in jobs}
    result = []
    for receipt in receipts:
        snapshot = receipt.get("job_snapshot", {})
        if receipt.get("status") != "received" or snapshot.get("rc") != 0:
            result.append(receipt)
            continue
        job = str(receipt["job"])
        key = keys.get(job)
        text = snapshot.get("stdout", "")
        stamps = re.findall(r"(?:^|\s)SubmitTime=(\S+)", text)
        ids = re.findall(r"(?:^|\s)JobId=(\S+)", text)
        generation = job_vertex(key["cluster"], job, stamps) if key and len(stamps) == 1 else None
        known_times = {r["submit_time"] for r in key.get("restart_history", [key])} if key else set()
        if ids == [job] and generation and generation["submit_time"] in known_times:
            result.append(receipt)
        else:
            result.append(dict(receipt, status="unverified-job-generation"))
    return result
