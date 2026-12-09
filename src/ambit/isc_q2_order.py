"""Replay Q2 with an evidenced producer-to-submission order."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from .isc_e1_native import binding_for, parse_job_id, submission_witnesses
from .isc_scope_acceptance import canonical_bytes
from .isc_scope_replay_source import pin, read_transport
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from .study_history_noaa import file_records

LOGIN = "white-lion-login"


def _bound_to(submission: dict | None, job: str) -> bool:
    return bool(submission and job and submission.get("job") == job
                and submission.get("verdict") == "unique")


def producer_open_precedes_submission(*, host: str, boot_id: str, open_exit_ns: int,
                                      consumer_job: str, submission: dict | None) -> bool:
    """Compare local boot times only after proving the submission endpoint."""
    return (_bound_to(submission, consumer_job) and bool(host and boot_id)
            and host == submission.get("native_host") and boot_id == submission.get("native_boot_id")
            and type(open_exit_ns) is int and type(submission.get("exec_boot_ns")) is int
            and 0 < open_exit_ns < submission["exec_boot_ns"])


def worker_completion_precedes_submission(*, producer_job: str, consumer_job: str, producer_state: str,
                                           completion_latest_ns: int | None, submission_earliest_ns: int | None,
                                           submission: dict | None) -> bool:
    """Compare bounds from the same authoritative scheduler history.

    An afterok dependency alone proves order to consumer start, so supply
    bounds for producer termination and consumer submission themselves.
    """
    return (_bound_to(submission, consumer_job) and bool(producer_job) and producer_job != consumer_job
            and producer_state == "COMPLETED"
            and type(completion_latest_ns) is int and type(submission_earliest_ns) is int
            and 0 < completion_latest_ns < submission_earliest_ns)


def _read_pinned(path: Path, expected: str) -> bytes:
    raw = path.read_bytes()
    if pin(raw) != expected:
        raise ValueError(f"{path}: retained SHA-256 differs")
    return raw


def _s1_submission(root: Path, run: dict, archived: dict) -> tuple[dict, str, dict, dict]:
    slot = run["case"]
    job = run["job_id"]
    hosts = run["capture_health"]
    snapshots = []
    candidates = []
    incomplete = []
    inputs = {}
    for host in sorted(hosts):
        basename = f"s1-{slot}"
        path = root / f"{basename}-replay-{host}.tar.gz"
        # The retained review pins the source bytes under their original relative names.
        original = str(Path("temp/isc-scope/contain") / path.name)
        digest = archived["inputs_sha256"][original]
        source = read_transport(path, expected_host=host, expected_job=None if host == LOGIN else job,
                                expected_transport_sha256=digest)
        inputs[str(path)] = digest
        stream = source.members.get("success/events.jsonl")
        records = decode_successful_exec_with_stdout(stream) if stream else ()
        if not records or records[-1].status.value != "stopped" or hosts[host]["success"] != "clean":
            incomplete.append(host)
        candidates.extend(witness for printed, witness in submission_witnesses(records) if printed == job)
        if host == LOGIN:
            login_boot = json.loads(source.members["capture-binding.json"])["boot_id"]
            opens = dict(file_records(source.members))
        else:
            result_path = root / f"{basename}-result-{host}.json"
            payload = result_path.read_bytes()
            inputs[str(result_path)] = pin(payload)
            wrapper = json.loads(payload)
            report = json.loads(wrapper["stdout"]) if wrapper.get("rc") == 0 else {}
            snapshots.append(report.get("live_scheduler"))
    if (not snapshots or not snapshots[0] or snapshots[0]["job"] != job
            or any(snapshot != snapshots[0] for snapshot in snapshots)):
        binding = dict(job=job, verdict="unresolved", reason="missing or inconsistent live scheduler snapshots")
    else:
        binding = binding_for(snapshots[0], candidates, incomplete, allow_wait=True)
    return binding, login_boot, opens, inputs


def _s1_answer(answer: dict, job: str, submission: dict, boot: str, opens: dict) -> dict:
    units = []
    for old in answer["units"]:
        unit = dict(old)
        if old["value"] is not None:
            proof = []
            if answer["view"] == "AMBIT":
                for ref in old["evidence"]:
                    if (ref.get("member") != "replay/filesystem/filesystem.raw"
                            or not ref["file"].endswith("-replay-white-lion-login.tar.gz")):
                        continue
                    record = opens[ref["record"]]
                    if (record.result >= 0 and record.flags & 64 and
                            producer_open_precedes_submission(host=LOGIN, boot_id=boot, open_exit_ns=record.exit_boot_ns,
                                                              consumer_job=job, submission=submission)):
                        proof.append(dict(record=ref["record"], producer_open_exit_boot_ns=record.exit_boot_ns))
            if proof:
                unit["order_witnesses"] = proof
            else:
                unit.update(label="unknown", value=None, score="unknown",
                            order_reason="producer-before-submission chain unavailable in this view")
        units.append(unit)
    if not units:
        return dict(answer)
    score = next(value for value in ("wrong", "unknown", "correct") if any(u["score"] == value for u in units))
    label = next(value for value in ("unknown", "declared", "resolved") if any(u["label"] == value for u in units))
    return dict(answer, units=units, score=score, label=label, value=[u["value"] for u in units])


def scenario_rows(stage: Path, retained: Path) -> tuple[list[dict], dict]:
    """Apply the new order predicate to all accepted scenario slots and views."""
    receipt = json.loads((stage / "receipt.json").read_bytes())["outputs_sha256"]
    inputs = {}

    def frozen(name: str) -> list:
        path = stage / name
        digest = receipt[name]
        inputs[str(path)] = digest
        return json.loads(_read_pinned(path, digest))["rows"]

    runs, answers = frozen("runs.json"), frozen("answers.json")
    rows = []
    for run in runs:
        old = [a for a in answers if a["run_id"] == run["run_id"] and a["question"] == "Q2"]
        row = dict(run_id=run["run_id"], scenario=run["scenario"], job=run.get("job_id"),
                   q2="scored" if old else "unscored in frozen scenario", views=[])
        if old:
            path = retained / f"{run['case']}-review.json"
            inputs[str(path)] = run["review_sha256"]
            archived = json.loads(_read_pinned(path, run["review_sha256"]))
            if old != [a for a in archived["answers"] if a["question"] == "Q2"]:
                raise ValueError(f"{path}: Q2 differs from accepted scenario answers")
            binding, boot, opens, local_inputs = _s1_submission(retained, run, archived)
            inputs.update(local_inputs)
            row["submission"] = binding
            for answer in old:
                updated = _s1_answer(answer, run["job_id"], binding, boot, opens)
                previous = {key: answer[key] for key in ("score", "label", "value")}
                row["views"].append(dict(before=previous, after=updated,
                                         changed=any(updated[k] != v for k, v in previous.items())))
        rows.append(row)
    return rows, inputs


def _e2b_binding(arm: dict, consumer_host: str, job: str) -> dict | None:
    decision = arm["hosts"].get(consumer_host, {}).get("decision") or {}
    binding = decision.get("binding")
    if decision.get("admitted") is not True or decision.get("job") != job or not _bound_to(binding, job):
        return None
    candidates = []
    for host, evidence in arm.get("native_evidence", {}).items():
        source = evidence["source"]
        if source["host"] != host or str(source["job"]) != job:
            return None
        candidates.extend((host, source["boot"], event) for event in source["submission_records"]
                          if parse_job_id(event["prefix"].encode(), len(event["prefix"].encode())) == job)
    if len(candidates) != 1:
        return None
    host, boot, event = candidates[0]
    if (host, boot, event["sequence"], event["pid"], event["exec_boot_ns"], event["time_ns"]) != (
            binding["native_host"], binding["native_boot_id"], binding["native_exec_sequence"],
            binding["native_pid"], binding["exec_boot_ns"], binding["write_boot_ns"]):
        return None
    return binding


def e2b_answer(arm: dict) -> dict:
    """Recheck the retained matching objects for one E2b arm."""
    before = arm.get("questions", {}).get("Q2")
    row = dict(slot=arm["slot"], route=arm["route"], mode=arm["mode"], job=arm.get("ordinary", {}).get("job"),
               before=before, after=None, changed=False, order_witnesses=[])
    if before is None:
        row["reason"] = "no scientific arm Q2 result retained"
        return row
    after = dict(before)
    row["after"] = after
    wanted = set(before["matching_producer_and_worker_objects"])
    if not wanted:
        return row
    job = row["job"]
    evidence = arm["native_evidence"]
    login = evidence[LOGIN]["source"]
    operands = arm["hosts"][LOGIN]["operands"]
    matched = set()
    for rank in operands["ranks"]:
        host, subject = rank.get("host"), rank.get("subject")
        if subject not in wanted or not rank.get("matched_export") or host not in evidence:
            continue
        source = evidence[host]["source"]
        if str(source["job"]) != job or source["boot"] != arm["hosts"][host]["boot_id"]:
            continue
        binding = _e2b_binding(arm, host, job)
        for read in source["inputs"]:
            if int(read["rank"]) != rank["rank"] or read["errno"] != 0:
                continue
            for opened in login["preparation_files"]:
                if (opened["errno"] == 0 and opened["flags"] & 3 and opened["object_enriched"]
                        and opened["input"] == subject and opened["inode"] == rank["inode"]
                        and opened["device"] == rank["login_device"]
                        and producer_open_precedes_submission(host=LOGIN, boot_id=login["boot"],
                                                              open_exit_ns=opened["at"], consumer_job=job,
                                                              submission=binding)):
                    matched.add(subject)
                    row["order_witnesses"].append(dict(subject=subject, producer_ordinal=opened["ordinal"],
                        producer_open_exit_boot_ns=opened["at"], consumer_host=host, consumer_rank=rank["rank"],
                        consumer_ordinal=read["ordinal"], submission=binding))
    after["matching_producer_and_worker_objects"] = sorted(matched)
    if before["status"] in {"evidenced", "partial", "unknown"}:
        after["status"] = ("unknown" if not matched else
                           "evidenced" if len(matched) == after["prepared_objects"] else "partial")
    row["changed"] = before != after
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review", type=Path, default=Path("review/isc27_v4"))
    parser.add_argument("--scenario-retained", type=Path, default=Path("temp/isc-scope/contain"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    scenarios, inputs = scenario_rows(args.review / "stage_f2", args.scenario_retained)
    stage = args.review / "stage_g/e2b"
    receipt = json.loads((stage / "receipt.json").read_bytes())
    arms = []
    cohorts = {"runs", "pilots", "pilot_attempts", "diagnostics"}
    for relative, digest in sorted(receipt["files_sha256"].items()):
        cohort = relative.split("/", 1)[0]
        if cohort in cohorts and relative.endswith(".json.gz"):
            path = stage / relative
            inputs[str(path)] = digest
            arm = e2b_answer(json.loads(gzip.decompress(_read_pinned(path, digest))))
            arms.append(dict(arm, cohort=cohort, archive=relative))
    if (len(scenarios) != 25 or sum(len(s["views"]) for s in scenarios) != 25
            or sum(a["cohort"] == "runs" for a in arms) != receipt["timed_arms"]):
        raise ValueError("the frozen replay population differs")
    scenario_changes = Counter((s["scenario"], a["after"]["view"]) for s in scenarios
                               for a in s["views"] if a["changed"])
    arm_changes = [a["slot"] for a in arms if a["changed"]]
    args.out.mkdir(parents=True, exist_ok=True)
    outputs = {"scenarios.json": scenarios, "e2b.json": arms}
    for name, result in outputs.items():
        (args.out / name).write_bytes(canonical_bytes(dict(rows=result)))
    (args.out / "receipt.json").write_bytes(canonical_bytes(dict(
        inputs_sha256=inputs, outputs_sha256={name: pin((args.out / name).read_bytes()) for name in outputs},
        scenarios=len(scenarios), e2b_records=len(arms), e2b_run_slots=receipt["timed_arms"],
        scenario_changes={f"{s}/{view}": n for (s, view), n in scenario_changes.items()},
        e2b_changes=arm_changes)))


if __name__ == "__main__":
    main()
