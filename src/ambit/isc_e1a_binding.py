"""Conservative joins from live Slurm job fields to existing native sbatch execs."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import PurePosixPath
import re

NANOSECOND = 1_000_000_000
CLOCK_OFFSET_LIMIT_NS = 5_000_000
SUBMIT_DELAY_LIMIT_NS = 5 * NANOSECOND
FIELDS = re.compile(r"(?:^|\s)([A-Za-z][A-Za-z0-9_:]*)=")


def parse_snapshot(text: str) -> dict:
    tokens = list(FIELDS.finditer(text))
    parts: dict[str, str] = {}
    relevant = {"JobId", "JobName", "UserId", "JobState", "Dependency",
                "SubmitTime", "Restarts", "AllocNode:Sid", "AllocNodeSid", "Command", "WorkDir"}
    for index, field in enumerate(tokens):
        key = field[1]
        if key in relevant:
            if key in parts:
                raise ValueError(f"duplicate Slurm field {key}")
            stop = tokens[index + 1].start() if index + 1 < len(tokens) else len(text)
            parts[key] = text[field.end():stop].strip()
    if parts.get("JobState") not in {"PENDING", "RUNNING", "CONFIGURING", "COMPLETING"}:
        raise ValueError("the scheduler record does not show a live job")
    identity = re.fullmatch(r"(.+):([0-9]+)", parts.get("AllocNode:Sid", parts.get("AllocNodeSid", "")))
    user = re.fullmatch(r"(.+)\(([0-9]+)\)", parts["UserId"])
    dependency = parts.get("Dependency", "(null)")
    if dependency in {"(null)", "None", "N/A"}:
        dependency = None
    else:
        dependency = re.sub(r"\((?:unfulfilled|fulfilled|failed)\)", "", dependency)
    stamp = datetime.fromisoformat(parts["SubmitTime"])
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    if not identity or not user or not re.fullmatch(r"[1-9][0-9]*", parts["JobId"]):
        raise ValueError("invalid Slurm identity")
    return dict(job=parts["JobId"], host=identity[1], alloc_sid=int(identity[2]), uid=int(user[2]),
                name=parts["JobName"], command=parts["Command"], workdir=parts["WorkDir"], dependency=dependency,
                submit_time=parts["SubmitTime"], restarts=int(parts["Restarts"]) if parts.get("Restarts", "").isdecimal() else None,
                submit_ns=int(stamp.timestamp()) * NANOSECOND, state=parts["JobState"])


def boot_interval(stamp: int, before: dict, after: dict) -> tuple[int, int] | None:
    if before["boot_id"] != after["boot_id"] or not before["boot_high"] <= stamp <= after["boot_low"]:
        return None
    bounds = [(sample["realtime_ns"] - sample["boot_high"], sample["realtime_ns"] - sample["boot_low"])
              for sample in (before, after)]
    floor, ceiling = min(p[0] for p in bounds), max(p[1] for p in bounds)
    if ceiling - floor > CLOCK_OFFSET_LIMIT_NS:
        return None
    return stamp + floor, stamp + ceiling


def argv_fields(argv: tuple[str, ...] | None) -> dict | None:
    if not argv or argv[0] != "/usr/bin/sbatch":
        return None
    values: dict[str, str] = {}
    for arg in argv[1:-1]:
        if not arg.startswith("--") or "=" not in arg and arg not in {"--parsable"}:
            return None
        name, _, value = arg.partition("=")
        if name in values:
            return None
        values[name] = value
    script = PurePosixPath(argv[-1])
    workdir = PurePosixPath(values.get("--chdir", ""))
    if not script.is_absolute() or not workdir.is_absolute() or not values.get("--job-name"):
        return None
    return dict(command=str(script), name=values["--job-name"], workdir=str(workdir),
                dependency=values.get("--dependency"))


def bind(snapshot: dict, execs: list[dict], boot_id: str) -> dict:
    candidates = []
    for item in execs:
        if item["host"] != snapshot["host"] or item["boot_id"] != boot_id:
            continue
        lo, hi = item["realtime_lo"], item["realtime_hi"]
        submit = snapshot["submit_ns"]
        if hi + SUBMIT_DELAY_LIMIT_NS < submit or lo >= submit + NANOSECOND:
            continue
        if item["uid"] is not None and item["uid"] != snapshot["uid"]:
            continue
        fields = argv_fields(item["argv"])
        if fields is not None and all(snapshot[k] == value for k, value in fields.items()):
            candidates.append(item)
    return dict(
        verdict="unique" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved",
        candidate_sequences=[item["sequence"] for item in candidates],
        candidate_pids=[item["pid"] for item in candidates],
        uid_missing_sequences=[item["sequence"] for item in candidates if item["uid"] is None],
    )
