"""Score ordinary and native answers on three fixed White Lion controls."""

import argparse
import json
from pathlib import Path

from .attributed_operations import encode, publication
from .ensemble_replay import replay as ensemble
from .hermes_revision_replay import jobs_for_replay, ordered_calls
from .hermes_science_replay import _ordinary
from .noaa_campaign_publication import pin
from .noaa_campaign_result import check_job
from .noaa_fixed_b_result import derive as noaa
from .trajectory_replay import recount as trajectory


def score_answers(oracle: dict, answers: dict) -> dict:
    counts = dict(correct=0, wrong=0, unresolved=0, unscored=0)
    questions = {}
    for key, expected in sorted(oracle.items()):
        observed = answers.get(key)
        state = "unresolved" if observed is None else "correct" if observed == expected else "wrong"
        counts[state] += 1
        questions[key] = dict(expected=expected, observed=observed, state=state)
    for key in sorted(answers.keys() - oracle.keys()):
        counts["unscored"] += 1
        questions[key] = dict(observed=answers[key], state="unscored")
    return dict(counts=counts, questions=questions)


def noaa_answers(root: Path, out: Path) -> dict:
    _, members = _ordinary(root, "login-fetch")
    calls = ordered_calls(members)
    job, = jobs_for_replay(members, calls, "B")
    call, = [item for item in calls if item.get("job_id") == job["job_id"]]
    ordinary = {"accepted_job": job["job_id"], "science": check_job(job, call, members)["passed"]}
    # Fixed B has eight explicit named policy probes and supplies both missing dates from login staging.
    oracle = {"accepted_job": "14886", "science": True, "proxy/policy": 8, "proxy/science": 0}
    capture = noaa(root, out)
    full = dict(ordinary)
    if capture["full_evidence"]:
        ranks = capture["rank_rows"]
        full["proxy/policy"] = sum(len(r["phase_records"]["policy_probe"]) for r in ranks)
        full["proxy/science"] = sum(len(r["phase_records"]["science_network"]) for r in ranks)
    return dict(ordinary=score_answers(oracle, ordinary), full=score_answers(oracle, full))


def fixed_answers(root: Path, family: str) -> dict:
    is_ensemble = family == "ensemble"
    reader = ensemble if is_ensemble else trajectory
    plan = json.loads((root / "plan.json").read_bytes())
    oracle = {}
    for case in plan["assignments"]:
        key = case["case"]
        oracle[f"{key}/science"] = True
        expected = case["groups"] if is_ensemble else case["actions"]
        for index, answer in enumerate(expected):
            subtask = f"{key}/job-{index + 1}"
            oracle[f"{subtask}/scheduler"] = True
            if is_ensemble:
                oracle[f"{subtask}/members"] = sorted(answer)
                oracle[f"{subtask}/forcing-opens"] = 1
            else:
                oracle[f"{subtask}/writers"] = [0] if answer == "produce" else []
                oracle[f"{subtask}/readers"] = [0] if answer == "analyze" else []
    scores = {}
    for mode in ("ordinary", "full"):
        rows = reader(root, include_native=mode == "full")["cases"]
        answers = {}
        for row in rows:
            key = row["case"]
            answers[f"{key}/science"] = (row.get("science") or {}).get("passed")
            for index, job in enumerate(row["jobs"]):
                subtask = f"{key}/job-{index + 1}"
                answers[f"{subtask}/scheduler"] = job["scheduler"]
                if is_ensemble:
                    answers[f"{subtask}/members"] = sorted(
                        a["member"] for a in job["attempts"] if a["identity"] and a["verdict"]["passed"])
                    if mode == "full" and job["covered"]:
                        answers[f"{subtask}/forcing-opens"] = sum(
                            o["result"] >= 0 and o["verified_backing"] and not o["write"] for o in job["opens"])
                elif mode == "full" and job["coverage"]["complete"]:
                    for role in ("writers", "readers"):
                        answers[f"{subtask}/{role}"] = sorted(job[role])
        scores[mode] = score_answers(oracle, answers)
    return scores


def run(evidence: Path, output: Path) -> None:
    roots = {name: evidence / run for name, run in {
        "NOAA": "ambit-worker-profiles-noaa-rf006", "trajectory": "ambit-worker-profiles-traj-t001",
        "ensemble": "ambit-worker-profiles-ens-e004"}.items()}
    with publication(output) as target:
        native = target / "noaa-native"
        native.mkdir()
        results = {"NOAA": noaa_answers(roots["NOAA"], native),
                   **{name: fixed_answers(roots[name], name) for name in ("trajectory", "ensemble")}}
        sources = {str(p.relative_to(evidence)): pin(p) for root in roots.values() for p in (
            *root.glob("*-records.tar.gz"), *root.glob("sealed-inputs/*.json"),
            *(p for p in (root / "plan.json", root / "bundle.json") if p.is_file()))}
        (target / "score.json").write_bytes(encode(dict(schema="ambit.study-source-ablation/v1",
                                                        results=results, sources=sources)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.evidence.resolve(), args.output.resolve())
