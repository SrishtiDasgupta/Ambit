"""Record fixed-slot attempts and authorize one retry for evidenced pre-body failures."""
from __future__ import annotations

from importlib import import_module
import json
from pathlib import Path
import re
import sys

from .isc_scope_acceptance import DEST, canonical_bytes, historical, pin, raw_differences, scenario, slot_id
from .isc_scope_campaign_review import historical_runs
from .isc_scope_replay_source import read_transport
from .isc_scope_s1_review import LOGIN, NODES
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation
from .study_history_noaa import life_sources
from .worker_profile_replay import _native_notices, _rank_process_intervals


def decision(attempt: int, qualified: bool, failures: list[dict]) -> str:
    if failures:
        return "retry" if attempt == 1 else "stop"
    return "accept" if qualified else "stop"


def read_object(path: Path) -> dict:
    return json.loads(path.read_bytes()) if path.is_file() else {}


def job_accounting(trial: dict, case: Path) -> dict[str, tuple[str, str]]:
    if any(field in trial for field in ("staging", "members_job")):
        roles = {"cache": trial.get("staging"), "members": trial.get("members_job")}
    elif any(field in trial for field in ("parent", "child")):
        roles = {role: dict(job_id=trial[role], accounting=read_object(case / f"accounting-{trial[role]}.json"))
                 for role in ("parent", "child") if trial.get(role)}
    else:
        roles = {"worker": trial}
    return {role: (str(row["job_id"]), (row.get("accounting") or {}).get("stdout", ""))
            for role, row in roles.items() if row and row.get("job_id")}


def readiness_failures(jobs: dict[str, tuple[str, str]]) -> list[dict]:
    failures = []
    for role, (job, raw) in jobs.items():
        # The S3 continuation is submitted after the parent's scientific step.
        if role == "child" and "parent" in jobs:
            continue
        rows = {fields[0]: fields for line in raw.splitlines() if len(fields := line.split("|")) in (4, 5)}
        batch = rows.get(f"{job}.batch")
        if batch and batch[2] == "70:0" and not any(
            key.startswith(job + ".") and key.removeprefix(job + ".").isdigit() for key in rows
        ):
            failures.append(dict(job=job, node=batch[-1], role=role, point="observer-admission"))
    return failures


def rank_gate_failures(root: Path, key: str, prefix: str, case: Path,
                       jobs: dict[str, tuple[str, str]], digests: dict[str, str]) -> list[dict]:
    failures = []
    logs = {"cache": "cache.stderr", "members": "members.stderr", "worker": "work/slurm.stderr"}
    if "parent" in jobs:
        logs["parent"] = f"parent-{jobs['parent'][0]}.err"
    for role, filename in logs.items():
        log = case / filename
        if role not in jobs or not log.is_file():
            continue
        stderr = log.read_text(errors="replace")
        gate_errors = {
            "egress-shared-directory-barrier": "AMBIT egress did not become ready on every worker rank",
            "egress-readiness-directory": "Invalid AMBIT worker readiness directory",
            "egress-policy-admission": "was not applied before the worker started",
        }
        points = [point for point, message in gate_errors.items() if message in stderr]
        if len(points) != 1:
            continue
        job, accounting = jobs[role]
        if not any(line.startswith(f"{job}.0|FAILED|") for line in accounting.splitlines()):
            continue
        for line in stderr.splitlines():
            match = re.fullmatch(r"srun: error: (white-lion-node[1-4]): task (\d+): Exited with exit code 1", line)
            if not match:
                continue
            host, rank = match[1], int(match[2])
            archive = root / f"{prefix}-{key}-replay-{host}.tar.gz"
            wrapper = read_object(root / f"{prefix}-{key}-result-{host}.json")
            if str(archive) not in digests or wrapper.get("rc") != 0:
                continue
            captured = json.loads(wrapper["stdout"])
            location = captured["scopes"][role]["replay_location"] if "scopes" in captured else ""
            source = read_transport(archive, expected_host=host, expected_job=job,
                                    expected_transport_sha256=digests[str(archive)], directory=location)
            if any(source.health.get(channel, {}).get("status") != "clean" for channel in ("process", "success")):
                continue
            binding, _, lifecycle, rows = life_sources(source.members)
            execs = [row for row in rows if isinstance(row, TrustedSuccessfulExecObservation)]
            notices = _native_notices(source.members["notices.jsonl"], host, binding["boot_id"])
            intervals, _ = _rank_process_intervals(lifecycle, execs, notices)
            owned = [row for row in execs if any(
                start <= row.boot_ns < end and identity == (int(job), 0, rank)
                for start, end, identity in intervals.get(row.exec_pid, [])
            )]
            if len(owned) == 1 and not owned[0].filename_truncated and owned[0].filename == (
                b"/opt/flexcluster/ambit-egress/worker-exec"
            ):
                failures.append(dict(job=job, node=host, rank=rank, role=role, point=points[0],
                                     stderr_sha256=pin(log.read_bytes()), wrapper_exec_sequence=owned[0].sequence))
    return failures


def delivery_receipts(root: Path, key: str) -> list[dict]:
    prefix = "s1" if key.startswith(("s1-", "s4-")) else "s2"
    receipts = []
    for host in (LOGIN, *NODES):
        wrapper = read_object(root / f"{prefix}-{key}-result-{host}.json")
        if wrapper.get("rc") != 0:
            receipts.append(dict(host=host, error=wrapper.get("stderr") or "host result unavailable"))
            continue
        data = json.loads(wrapper["stdout"])
        by_role = data.get("scopes", {"controller" if host == LOGIN else "worker": data})
        if data.get("missing_scope"):
            receipts.append(dict(host=host, role=data["missing_scope"], error=data["error"]))
        for role, scope in by_role.items():
            terminal = scope["terminal"]
            storage = terminal["storage"]
            receipts.append(dict(host=host, role=role, job=scope.get("job"),
                                 closed=storage["archive_publication_complete_for_closed_streams"],
                                 terminals=storage["archive_terminal_receipts"], errors=storage["errors"]))
    return receipts


def attempt_key(slot: str, attempt: int, namespace: str = "") -> str:
    if re.fullmatch(r"s(?:1|2b?|3|4)-0[1-5]", slot) is None or attempt not in (1, 2):
        raise ValueError("unrecognized fixed slot or attempt")
    if namespace not in ("", "-f1", "-f2"):
        raise ValueError("unrecognized scenario release namespace")
    return slot + namespace + ("-r2" if attempt == 2 else "")


def attempt_evidence(root: Path, slot: str, attempt: int, namespace: str = "") -> tuple:
    key = attempt_key(slot, attempt, namespace)
    prefix = "s1" if slot.startswith(("s1-", "s4-")) else "s2"
    ordinary = root / f"{prefix}-ordinary" / key
    cases = read_object(ordinary / "controller-result.json").get("cases", [])
    trial = cases[0] if len(cases) == 1 else read_object(ordinary / slot / "result.json")
    jobs = job_accounting(trial, ordinary / slot)
    if not jobs and prefix == "s2":
        submissions = {role: read_object(ordinary / slot / f"{role}-submission.json")
                       for role in ("cache", "members")}
        jobs = job_accounting(dict(staging=submissions["cache"], members_job=submissions["members"]), ordinary / slot)
    digests = {str(path): pin(path.read_bytes()) for host in (LOGIN, *NODES)
               if (path := root / f"{prefix}-{key}-replay-{host}.tar.gz").is_file()}
    failures = readiness_failures(jobs) + rank_gate_failures(root, key, prefix, ordinary / slot, jobs, digests)
    if namespace and failures:
        for host in NODES:
            wrapper = read_object(root / f"{prefix}-{key}-result-{host}.json")
            if wrapper.get("rc") != 0:
                failures = []
                break
            result = json.loads(wrapper["stdout"])
            if result.get("flagged_submissions"):
                failures = []
                break
    return key, trial, jobs, digests, failures


def prepare_retry(root: Path, slot: str, *, namespace: str = "", destination: Path | None = None) -> None:
    first, second = (attempt_key(slot, index, namespace) for index in (1, 2))
    previous, = [row for row in read_object((destination or DEST) / "attempts.json")["rows"]
                 if row["slot"] == slot and row["attempt"] == 1 and row["action"] == "retry"]
    family = slot.split("-")[0]
    prefix = "s1" if family in {"s1", "s4"} else "s2"
    folder = root / f"{prefix}-inputs"
    source, target = folder / first, folder / second
    label = f"ambit-worker-profiles-isc-{family}-scoped-{first}".encode()
    prepared = {}
    for path in sorted(source.iterdir()):
        raw = path.read_bytes()
        prepared[path.name] = raw.replace(label, label + b"-r2")
    if not prepared or not any(label + b"-r2" in payload for payload in prepared.values()):
        raise ValueError("retry input has no relocatable per-attempt namespace")
    target.mkdir()
    for name, payload in prepared.items():
        (target / name).write_bytes(payload)
    (target / "retry-inputs-receipt.json").write_bytes(canonical_bytes(dict(
        previous_jobs=previous["jobs"], original_sha256={name: pin((source / name).read_bytes()) for name in prepared},
        relocated_sha256={name: pin(raw) for name, raw in prepared.items()})))


def review_attempt(root: Path, slot: str, attempt: int, reader: str, *, namespace: str = "") -> None:
    key, trial, jobs, _, failures = attempt_evidence(root, slot, attempt, namespace)
    if failures:
        report = dict(qualified=False, run=trial, answers=[], pre_body_infrastructure_failures=failures,
                      reason="retained pre-body infrastructure failure")
    else:
        try:
            report = import_module("." + reader, __package__).review(root, key)
        except (ValueError, KeyError, FileNotFoundError) as error:
            report = dict(qualified=False, run=trial, answers=[],
                          reason=f"replay failed: {error}", jobs={role: job for role, (job, _) in jobs.items()})
    with (root / f"{key}-attempt-review.json").open("xb") as file:
        file.write(canonical_bytes(report))


def record(root: Path, slot: str, attempt: int, play_rc: int, destination: Path = DEST, *, namespace: str = "") -> str:
    key, trial, jobs, digests, failures = attempt_evidence(root, slot, attempt, namespace)
    report_path = root / f"{key}-attempt-review.json"
    report = read_object(report_path)
    indexed = destination / "attempts.json"
    attempts = read_object(indexed).get("rows", [])
    previous = [row for row in attempts if row["slot"] == slot and row["attempt"] == 1]
    if attempt == 2:
        if len(previous) != 1 or previous[0]["action"] != "retry":
            raise ValueError(f"{slot}: no recorded first-attempt retry eligibility")
        if set(previous[0]["jobs"].values()).intersection(job for job, _ in jobs.values()):
            raise ValueError(f"{slot}: retry reused a job ID")
    qualified = play_rc == 0 and report.get("qualified") is True
    action = decision(attempt, qualified, failures)
    entry = dict(slot=slot, attempt=attempt, jobs={role: job for role, (job, _) in jobs.items()},
                 nodes=list(NODES), failures=failures, action=action, play_rc=play_rc,
                 answers=len(report.get("answers", [])), archives_sha256=digests,
                 delivery=delivery_receipts(root, key),
                 failure_point=(", ".join(item["point"] for item in failures) if failures else
                                None if qualified else report.get("reason", "replay, outcome or delivery gate")),
                 attempt_review_sha256=pin(report_path.read_bytes()) if report_path.is_file() else None)
    if failures and trial.get("run_id"):
        historical_rows, inputs = historical()
        kind = scenario(dict(trial, scenario=slot.rsplit("-", 1)[0]))
        expected = [row for row in historical_rows if scenario(row) == kind and
                    slot_id(row["run_id"], kind) == slot.rsplit("-", 1)[1]]
        reference, = [row for row in historical_runs(inputs) if scenario(row) == kind and
                      slot_id(row["run_id"], kind) == slot.rsplit("-", 1)[1]]
        target = destination / f"{key.replace('-', '_')}_attempt_diff.json"
        target.write_bytes(canonical_bytes(dict(scored=False, failures=failures, historical_inputs_sha256=inputs,
                                               raw_run_differences=raw_differences(reference, trial),
                                               raw_answer_differences=raw_differences(expected, []))))
        entry["diff_sha256"] = pin(target.read_bytes())
        entry["answers"] = 0
    attempts = [row for row in attempts if (row["slot"], row["attempt"]) != (slot, attempt)] + [entry]
    attempts.sort(key=lambda row: (("s1", "s2", "s2b", "s3", "s4").index(row["slot"].rsplit("-", 1)[0]),
                                  row["slot"], row["attempt"]))
    indexed.write_bytes(canonical_bytes(dict(rows=attempts)))
    lines = ["# Fixed scenario attempts", "", "| Slot | Attempt | Job IDs | Nodes | Failure point | Action |",
             "| --- | --- | --- | --- | --- | --- |"]
    for row in attempts:
        ids = ", ".join(f"{role} {job}" for role, job in row["jobs"].items()) or "No job ID recovered"
        nodes = ", ".join(sorted({item["node"] for item in row["failures"]})) or ", ".join(row["nodes"])
        lines.append(f"| {row['slot']} | {row['attempt']} | {ids} | {nodes} | "
                     f"{row['failure_point'] or 'None'} | {row['action']} |")
    (destination / "attempts.md").write_text("\n".join(lines) + "\n")
    return action


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare_retry(Path(sys.argv[2]), sys.argv[3])
    elif sys.argv[1] == "review":
        review_attempt(Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5])
    else:
        print(record(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), int(sys.argv[4])))
