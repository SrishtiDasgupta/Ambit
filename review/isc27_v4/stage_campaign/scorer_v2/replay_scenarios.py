"""Replay the accepted F2 scenario masks with the prospective Q1 and Q2 rules."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import tarfile
from tempfile import TemporaryDirectory

from src.ambit.isc_campaign_file_lineage import exit_before_submission, file_lineage, process_lifetime, staged_miss
from src.ambit.isc_campaign_v4_analysis import VIEWS, score
from src.ambit.isc_campaign_v4_normalize import read_operations
from src.ambit.isc_e1_native import parse_job_id
from src.ambit.isc_scope_replay_source import pin, read_transport
from src.ambit.isc_scenario_stage_c import extract_login
from src.ambit.study_history_noaa import file_records
from src.ambit.isc_view_first_test import sockets

STAGE = Path("review/isc27_v4/stage_f2")
RETAINED = Path("temp/isc-scope/contain")
LOGIN = "white-lion-login"
SCORES = ("correct", "wrong", "unknown")


def read(path: Path, expected: str) -> dict:
    raw = path.read_bytes()
    if pin(raw) != expected:
        raise ValueError(f"{path} differs from its retained pin")
    return json.loads(raw)


def scope(pins: dict, host: str, job: str | None, suffix: str = ""):
    path, = [Path(name) for name in pins if name.endswith(f"-replay-{host}.tar.gz")]
    directory = ""
    if suffix:
        with tarfile.open(path) as archive:
            directory, = [name.split("/")[0] for name in archive.getnames()
                          if name.endswith(f"{suffix}/replay/capture-binding.json")]
    return read_transport(path, expected_host=host, expected_job=job,
                          expected_transport_sha256=pins[str(path)], directory=directory)


def retained_call(pair: dict) -> dict:
    start, end = pair["dispatch"], pair.get("returned", pair.get("return"))
    if (start["host"], start["boot_id"], start["pid"]) != (end["host"], end["boot_id"], end["pid"]):
        raise ValueError("Call receipt lifetime changed")
    return dict(host=start["host"], boot=start["boot_id"], dispatch_ns=start.get("time_ns", start.get("boot_ns")),
                returned_ns=end.get("time_ns", end.get("boot_ns")))


def s1_misses(case: dict, answers: list[dict], pins: dict) -> dict:
    misses = {}
    ambit, = [row for row in answers if row["view"] == "AMBIT" and row["question"] == "Q1"]
    for row in ambit["units"]:
        if row["day"] not in case["unstaged"]:
            continue
        filesystem, network = row["evidence"]
        replay = scope(pins, row["host"], case["job_id"])
        opened = dict(file_records(replay.members))[filesystem["record"]]
        connect = dict(sockets(replay.members, "network-connect", {opened.tgid}))[network["record"]]
        if (opened.tgid != connect.tgid or connect.operation.value != "connect"
                or replay.path != Path(filesystem["file"]) or replay.path != Path(network["file"])):
            raise ValueError("The frozen rank locator differs from the native records")
        common = dict(host=row["host"], boot=json.loads(replay.members["capture-binding.json"])["boot_id"],
                      job=case["job_id"], step="0", rank=row["rank"])
        result = staged_miss([dict(common, errno=opened.result_errno, returned_at=opened.exit_boot_ns)],
                             [dict(common, at=connect.entry_boot_ns)])
        if result:
            misses[row["unit"]] = row["evidence"]
    return misses


def merge_q2(views: dict) -> list:
    result = {}
    for view, candidates in views.items():
        for candidate in candidates:
            identity = candidate["unit"]
            key = json.dumps(identity, sort_keys=True)
            row = result.setdefault(key, dict(question="Q2", unit=identity, eligible=True, views={},
                                              reason="No witnessed cross-call answer in this view"))
            missing = candidate["reason"]
            row["views"][view] = dict(label="unknown" if missing else "resolved", reason=missing,
                                      value=None if missing else True, evidence=candidate["evidence"])
    return list(result.values())


def adapt_s2(case: dict, pins: dict, staging: Path) -> list:
    calls = {name: retained_call(case[field]) for name, field in (("A", "staging"), ("B", "members_job"))}
    jobs = {name: case[field]["job_id"] for name, field in (("A", "staging"), ("B", "members_job"))}
    members_launch, = [Path(name) for name in pins if name.endswith("/members-launch.json")]
    stage_launch, = [Path(name) for name in pins if name.endswith("/cache-launch.json")]
    manifest = {"files": {}}
    for owner, original in (("A", stage_launch), ("B", members_launch)):
        target = f"jobs/{jobs[owner]}/launch.json"
        path = staging / target
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(read(original, pins[str(original)])))
        manifest["files"][target] = {}
    operations = []
    for host in sorted(case["node_truth"]):
        independently_staged = case["node_truth"][host]
        for owner, suffix in (("A", "-cache"), ("B", "-members")):
            archive = scope(pins, host, jobs[owner], suffix)
            rows, _, _ = read_operations(archive, {}, staging, manifest)
            for row in rows:
                if row["operation"] != "open" or row["step"] != "0" or row["rank"] is None:
                    continue
                row["call"] = owner
                # A fixture-owned created and hashed object supplies a regular-file witness
                # when the independently recorded inode and Linux major/minor also agree.
                raw = independently_staged["device"]
                major = (raw >> 8 & 0xFFF) | (raw >> 32 & ~0xFFF)
                minor = (raw & 0xFF) | (raw >> 12 & ~0xFF)
                if (row.get("object_id") and row["object_id"][-3:] ==
                        [major, minor, independently_staged["inode"]]):
                    row["regular"] = True
                operations.append(row)
    # The worker masks expose application read opens only. Their producer evidence is absent.
    units = merge_q2({"AMBIT": file_lineage(operations, calls, {})})
    members = {}
    for name in pins:
        source = Path(name)
        if source.parent.name != "work" or not source.name.startswith("member-") or source.suffix != ".json":
            continue
        member = read(source, pins[name])
        members[member["host"]] = member, name
    for unit in units:
        identity = unit["unit"][-1]
        host = identity[0] if isinstance(identity, tuple) else None
        if host not in members:
            continue
        member, name = members[host]
        staged = case["node_truth"][host]
        complete = staged["staging_after"]
        invoked = member.get("before", {})
        if (member.get("raw_sha256") == staged.get("sha256") and member.get("job_id") == jobs["B"]
                and complete.get("boot_id") == invoked.get("boot_id")
                and type(invoked.get("time_ns")) is int and complete["time_ns"] < invoked["time_ns"]
                and (staged.get("created") is True or (staged.get("seed") or {}).get("sha256") == staged["sha256"])):
            unit["truth"] = dict(source="fixed_fixture", value=True, evidence=[
                {"file": str(STAGE / "runs.json"), "case": case["case"], "host": host, "field": "node_truth"},
                {"file": name, "sha256": pins[name], "field": "raw_sha256"},
            ])
    return units


def adapt_s4(case: dict, pins: dict, staging: Path, exit_checks: list) -> list:
    calls = {name: retained_call(call) for name, call in zip(("A", "B"), case["calls"])}
    login_scope = scope(pins, LOGIN, None)
    worker_scopes = {host: scope(pins, host, case["job_id"]) for host in case["science"]["hosts"]}
    ordinary_path, = [Path(name).parent.parent for name in pins if name.endswith("/download-process.json")]
    _, _, writer_rows = extract_login(RETAINED, [case], {}, scoped_captures=worker_scopes | {LOGIN: login_scope},
                                      ordinary_root=ordinary_path)
    output_paths = [row["path"] for row in case["download"]["files"]]
    parent_dirs = {str(Path(path).parent) for path in output_paths}
    parent, = parent_dirs
    target = f"jobs/{case['job_id']}/launch.json"
    launch = staging / target
    launch.parent.mkdir(parents=True)
    launch.write_text(json.dumps({"binds": [parent + ":/job-inputs:ro"]}))
    manifest = {"files": {target: {}}, "shared_filesystem_roots": ["/nfshome"]}
    login, submissions, _ = read_operations(login_scope, {}, staging, {"files": {}})
    if any(login_scope.health[channel]["status"] != "clean" for channel in ("process", "success", "filesystem")):
        raise ValueError("S4 login witnesses did not close cleanly")
    job = case["job_id"]
    native = [(event.sequence, output.boot_ns) for identifier, (_, event, output) in submissions if identifier == job]
    submitters = [row for row in login if row.get("filename") == "/usr/bin/sbatch"]
    ambit = None
    if len(native) == 1:
        match = [row for row in submitters if row["evidence"]["ordinal"] == native[0][0]]
        if len(match) == 1:
            ambit = match[0]
    call = case["calls"][1]
    returned = call["tool_result"]["stdout"].encode()
    conventional = [row for row in submitters if calls["B"]["dispatch_ns"] <= row["at"] <= calls["B"]["returned_ns"]
                    and any(item["operation"] == "fork" and item["pid"] == row["pid"]
                            and item["at"] == row["birth"] and item["creator_pid"] == call["dispatch"]["pid"]
                            and calls["B"]["dispatch_ns"] <= item["at"] for item in login)]
    v4 = conventional[0] if parse_job_id(returned, len(returned)) == job and len(conventional) == 1 else None
    opens = {row["evidence"]["ordinal"]: row for row in login if row["operation"] == "open"}
    operations = [row for row in login if row["operation"] == "exit"]
    checks = {}
    for writer in writer_rows:
        if case["calls"][0]["dispatch"]["pid"] not in writer["ancestors"]:
            continue
        opened = opens[writer["evidence"]["record"]]
        if opened["pid"] != writer["pid"]:
            raise ValueError("S4 writer lifetime differs from its pinned open")
        observed = dict(opened, path=writer["path"], call="A", mutation=True, regular=True,
                        resolved_host_path=writer["path"], shared_path=True, evidence=writer["evidence"])
        operations.append(observed)
        finished = [row for row in operations if row["operation"] == "exit" and process_lifetime(row)
                    and process_lifetime(row) == process_lifetime(observed)]
        exited = finished[0] if len(finished) == 1 else None
        comparison = {}
        for view, submission in (("AMBIT", ambit), ("V4", v4)):
            applies = exit_before_submission(observed, exited, submission)
            comparable = exited and submission and (exited["host"], exited["boot"]) == (
                submission["host"], submission["boot"])
            comparison[view] = dict(
                order_established=applies,
                writer_exit_ns=exited["at"] if exited else None,
                submit_exec_ns=submission["at"] if submission else None,
                exit_minus_exec_ns=exited["at"] - submission["at"] if comparable else None,
                exit_evidence=exited["evidence"] if exited else None,
                submission_evidence=submission["evidence"] if submission else None,
                reason=("Writer exited before sbatch" if applies else
                        "Writer exited at or after sbatch" if comparable and exited["at"] >= submission["at"]
                        else "Unique same-boot exit-before-sbatch witness unavailable"))
        checks[writer["path"]] = dict(host=LOGIN, boot=writer["boot_id"], writer_pid=writer["pid"],
                                      views=comparison, native_stdout_boot_ns=native[0][1] if ambit else None)
    for archive in worker_scopes.values():
        events, _, _ = read_operations(archive, {}, staging, manifest)
        operations.extend(dict(row, call="B", regular=True) for row in events
                          if row["operation"] == "open" and row["rank"] is not None and row["step"] == "0"
                          and row.get("resolved_host_path") in output_paths)
    # Present the new submission witness only to the exit test so the replay
    # measures this rule in isolation from the existing writable-open rule.
    operations.sort(key=lambda r: r["evidence"]["file"])
    units = merge_q2({"AMBIT": file_lineage(operations, calls, {}, exit_submissions={job: ambit})})
    for unit in units:
        check = checks[unit["unit"][-1]]
        by_view = check["views"]
        by_view["AMBIT"]["outcome"] = unit["views"]["AMBIT"]["label"]
        by_view["V4"].update(outcome="unknown", producer_call="Detached write outside call A's J2 window")
        by_view["V1"] = dict(outcome="unknown", reason="No login process exit or exec events")
        by_view["V2"] = dict(outcome="unknown", reason="No login process exit or exec events")
        by_view["V3"] = dict(outcome="unknown", reason="No call-result job ID or worker reader")
        exit_checks.append(dict(case=case["case"], unit=unit["unit"], **check))
    return units


def carry_unchanged(case: dict, answers: list[dict], amended: dict) -> None:
    """Feed the frozen unchanged observations and independent truth to the same scorer."""
    for answer in answers:
        question = answer["question"]
        if question == "Q2" or (case["scenario"] == "S1" and question == "Q1"):
            continue
        for atom in answer.get("units", [answer]):
            key = question, atom["unit"]
            row = amended.setdefault(key, dict(question=question, unit=[atom["unit"]], eligible=True, views={}))
            if atom.get("expected") is not None:
                row["truth"] = dict(source="fixed_fixture", value=atom["expected"], evidence=atom["truth_evidence"])
            elif case["scenario"] == "S3" and question == "Q3":
                row["truth"] = dict(source="scheduler", value=[case["parent"], case["child"]],
                                    evidence=[{"file": str(STAGE / "runs.json"), "case": case["case"],
                                               "fields": ["parent", "child"]}])
            row["views"][answer["view"]] = dict(value=atom["value"], label=atom["label"],
                                               evidence=atom.get("evidence", []))


def replay() -> dict:
    pins = json.loads((STAGE / "receipt.json").read_bytes())["outputs_sha256"]
    runs = read(STAGE / "runs.json", pins["runs.json"])["rows"]
    original = read(STAGE / "answers.json", pins["answers.json"])["rows"]
    groups, raw, examined, answer_changes = {}, [], [], []
    exit_checks = []
    for row in original:
        groups.setdefault(row["run_id"], []).append(row)
    for case in runs:
        old = groups[case["run_id"]]
        family = case["scenario"]
        relevant = [row for row in old if row["question"] in {"Q1", "Q2"}]
        path = RETAINED / f"{case['case']}-review.json"
        amendments = {}
        if family in {"S1", "S2", "S2b", "S4"}:
            review = read(path, case["review_sha256"])
            transport = review["inputs_sha256"]
            with TemporaryDirectory() as output:
                if family in {"S2", "S2b"}:
                    for unit in adapt_s2(case, transport, Path(output)):
                        amendments["Q2", json.dumps(unit["unit"])] = unit
                elif family == "S4":
                    for unit in adapt_s4(case, transport, Path(output), exit_checks):
                        amendments["Q2", json.dumps(unit["unit"])] = unit
                if family == "S1":
                    misses = s1_misses(case, relevant, transport)
                    for answer in (r for r in relevant if r["question"] == "Q1"):
                        for unit in answer["units"]:
                            key = "Q1", unit["unit"]
                            expected = "not staged" if unit["day"] in case["unstaged"] else unit["expected"]
                            fixed = amendments.setdefault(key, dict(question="Q1", unit=[unit["unit"]],
                                eligible=True, views={}, truth=dict(source="fixed_fixture", value=expected,
                                                                   evidence=unit["truth_evidence"])))
                            value = unit["value"]
                            label = unit["label"]
                            refs = unit["evidence"]
                            if answer["view"] == "AMBIT" and unit["day"] in case["unstaged"]:
                                if unit["unit"] in misses:
                                    value, label, refs = "not staged", "resolved", misses[unit["unit"]]
                                else:
                                    value, label = None, "unknown"
                            fixed["views"][answer["view"]] = dict(value=value, label=label, evidence=refs)
                            if value != unit["value"] or expected != unit["expected"] or label != unit["label"]:
                                answer_changes.append(dict(scenario=family, case=case["case"], question="Q1",
                                                           view=answer["view"], unit=unit["unit"],
                                                           before=dict(value=unit["value"], truth=unit["expected"],
                                                                       label=unit["label"]),
                                                           after=dict(value=value, truth=expected, label=label)))
        carry_unchanged(case, old, amendments)
        raw.append(dict(case=case["case"], scenario=family, units=list(amendments.values())))
        examined.append(case["case"])
    new = Counter()
    before = Counter()
    for row in original:
        for unit in row.get("units", [row]):
            before[row["scenario"], row["question"], row["view"], unit["score"]] += 1
    for row in raw:
        for answer in score(row["units"])["rows"]:
            new[row["scenario"], answer["question"], answer["view"], answer["outcome"]] += 1
    categories = (*SCORES, "resolved", "declared")
    cells = []
    for key in sorted({item[:3] for item in before | new}):
        old = {outcome: before[(*key, outcome)] for outcome in categories}
        now = {outcome: new[(*key, outcome)] for outcome in categories}
        if old != now:
            cells.append(dict(scenario=key[0], question=key[1], view=key[2], before=old, after=now))
    evidence_only = lambda counts: {outcome: sum(n for (_, _, view, status), n in counts.items()
                                  if view == "AMBIT" and status == outcome) for outcome in categories}
    return dict(compared_slots=examined, changed_cells=cells, changed_q1_answers=answer_changes, rows=raw,
                s4_exit_checks=exit_checks,
                ambit_before=evidence_only(before), ambit_after=evidence_only(new))


if __name__ == "__main__":
    import sys
    Path(sys.argv[1]).write_text(json.dumps(replay(), sort_keys=True, indent=2) + "\n")
