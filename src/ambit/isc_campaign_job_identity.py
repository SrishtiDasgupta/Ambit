"""Cross-trial Slurm job identity, in the White Lion scheduler's time zone (UTC)."""
from datetime import datetime, timezone


def job_vertex(cluster: str, job: str, times: list[str]) -> dict | None:
    stamps = set()
    for raw in times:
        if not raw or raw in {"Unknown", "N/A", "None"}:
            continue
        stamp = datetime.fromisoformat(raw)
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        stamps.add(stamp.astimezone(timezone.utc).isoformat())
    if len(stamps) > 1:
        raise ValueError(f"Trial inventory contains multiple SubmitTime values for {cluster} job {job}")
    if not stamps:
        return None
    return dict(cluster=cluster, job_id=job, submit_time=stamps.pop())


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
        if key and ids == [job] and len(stamps) == 1 and job_vertex(key["cluster"], job, stamps) == key:
            result.append(receipt)
        else:
            result.append(dict(receipt, status="unverified-job-generation"))
    return result
