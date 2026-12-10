"""Replay the three job-level Q3 views for a collected S3b or S3c slot."""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from src.ambit.isc_e1_native import bindings
from src.ambit.isc_e1a_binding import parse_snapshot
from src.ambit.isc_scope_replay_source import read_transport


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def score_slot(slot: str) -> dict:
    if not re.fullmatch(r"s3[bc]-0[1-5]", slot):
        raise ValueError(slot)
    evidence = ROOT / "temp/isc-scope/contain"
    case = evidence / "s2-ordinary" / slot / ("s3-" + slot[-2:])
    trial = read(case / "result.json")
    parent = read(case / "returned-tool-result.json")["stdout"].strip()
    assert parent == trial["parent"]
    direct = {parent: "parent-call"}
    if (case / "post-tool-result.json").exists():
        direct[read(case / "post-tool-result.json")["stdout"].strip()] = "post-call"
    with (HERE / f"{slot}.psv").open() as stream:
        accounting = {r["JobID"]: r for r in csv.DictReader(stream, delimiter="|")}
    login_path = evidence / f"s2-{slot}-replay-white-lion-login.tar.gz"
    sha = hashlib.sha256(login_path.read_bytes()).hexdigest()
    login = read_transport(login_path, expected_host="white-lion-login", expected_job=None,
                           expected_transport_sha256=sha)
    rows = []
    roles = ("child", "post") if slot.startswith("s3b") else ("child",)
    for role in roles:
        job = trial.get(role)
        if not job and (case / f"{role}-submit.json").is_file():
            job = read(case / f"{role}-submit.json")["stdout"].strip()
        if not job:
            rows.append(dict(role=role, job=None, outcome="no recorded submission", scores=None))
            continue
        args = shlex.split(accounting[job]["SubmitLine"])
        deps = [m[1] for arg in args if (m := re.fullmatch(r"--dependency=afterok:([1-9]\d*)", arg))]
        inferred = direct.get(deps[0]) if len(deps) == 1 else None
        native = None
        witnesses = []
        if role == "post":
            submit = read(case / "post-submit.json")
            observed, = bindings([login.members["success/events.jsonl"]],
                                 [parse_snapshot(read(case / "post-scheduler.json")["stdout"])])
            if (observed["verdict"] == "unique" and observed["native_boot_id"] ==
                    submit["before"]["boot_id"] == submit["after"]["boot_id"] and
                    submit["before"]["boot_high"] <= observed["exec_boot_ns"] <= submit["after"]["boot_low"]
                    and submit["argv"] == read(case / "post-tool-call.json")["argv"]):
                native = "post-call"
            witnesses.append(observed)
        else:
            for n in range(1, 5):
                wrapper = read(evidence / f"s2-{slot}-result-white-lion-node{n}.json")
                if wrapper["rc"] != 0:
                    continue
                worker = json.loads(wrapper["stdout"])
                verdict = worker["scopes"].get("child", {}).get("submission_admission",
                          worker.get("flagged_submissions", {}).get(job, {}))
                witnesses.append({"host": f"white-lion-node{n}", "admitted": verdict.get("admitted"),
                                  "chain": verdict.get("chain"), "reason": verdict.get("reason"),
                                  "binding": verdict.get("binding", {}).get("verdict")})
            if len(witnesses) == 4 and all(w["admitted"] and w["binding"] == "unique" and
                                           w["chain"] == [parent, job] for w in witnesses):
                native = "parent-call"
        truth = "post-call" if role == "post" else "parent-call"
        answers = {"V4": direct.get(job), "V4+dep": direct.get(job) or inferred, "AMBIT": native}
        rows.append(dict(role=role, job=job, state=accounting[job]["State"], truth=truth, answers=answers,
                         scores={v: "unknown" if a is None else "correct" if a == truth else "wrong"
                                 for v, a in answers.items()}, dependency_only=inferred, witnesses=witnesses))
    return dict(slot=slot, parent=parent, trial=trial, login_replay_sha256=sha, rows=rows)


if __name__ == "__main__":
    print(json.dumps(score_slot(sys.argv[1]), sort_keys=True, indent=2))
