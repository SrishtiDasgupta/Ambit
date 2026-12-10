"""Reproduce the SubmitLine sensitivity on the frozen F2 Q3 population."""
from __future__ import annotations
import csv
import json
import re
import shlex
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
rows = json.loads((HERE.parents[1] / "stage_f2/answers.json").read_bytes())["rows"]
with (HERE / "frozen_submit_lines.psv").open() as stream:
    lines = {r["JobID"]: shlex.split(r["SubmitLine"]) for r in csv.DictReader(stream, delimiter="|")}


def parent(job: str) -> str | None:
    matches = [m[1] for arg in lines[job] if (m := re.fullmatch(r"--dependency=afterok:([1-9]\d*)", arg))]
    return matches[0] if len(matches) == 1 else None


print("| Scenario | Assignment | Frozen V4 | V4 + SubmitLine |")
print("|---|---|---|---|")
for scenario in ("S1", "S2", "S2b", "S3", "S4"):
    eligible = [r for r in rows if (r["scenario"], r["question"], r["view"]) == (scenario, "Q3", "V4")]
    if not eligible:
        print(f"| {scenario} | All | No frozen Q3 unit | No frozen Q3 unit |")
    for row in eligible:
        slot = row["run_id"].split("/")[-1]
        score = row["score"]
        if scenario == "S3":
            case = ROOT / Path(row["evidence"][0]["file"]).parent
            returned = json.loads((case / "returned-tool-result.json").read_bytes())["stdout"].strip()
            inferred = [job for job in lines if parent(job) == returned]
            truth = json.loads((case / "result.json").read_bytes())
            score = ("correct" if [returned, *inferred] == [truth["parent"], truth["child"]] else
                     "wrong" if inferred else "unknown")
        else:
            assert scenario == "S4"
            for unit in row["units"]:
                job = unit["independently_returned_job"]
                assert job is None or parent(job) is None
        print(f'| {scenario} | {slot} | {row["score"]} | {score} |')
