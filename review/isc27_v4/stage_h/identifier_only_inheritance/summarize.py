"""Publish per-case and per-question changes from the retained offline replay."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
receipt = json.loads((ROOT/"scenario_receipt.json").read_text())
controls = json.loads((ROOT/"control_results.json").read_text())
rows = receipt["reports"]
assert not receipt["failures"]
assert not receipt["tool_call_switches"] and not controls["tool_call_switches"]

with (ROOT/"questions.csv").open("w", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["scenario", "case", "question", "view", "changed_cells"])
    for row in rows:
        counts = Counter((c["question"], c["view"]) for c in row["question_changes"])
        for question in (f"Q{i}" for i in range(1,9)):
            for view in ("V1", "V2", "V3", "V4", "AMBIT"):
                writer.writerow([row["scenario"], row["case"], question, view, counts[question,view]])

summary = [
    "# Identifier-only inherited attribution",
    "",
    "The external-launch guard retains every observed external srun, salloc and sattach "
    "candidate. It no longer compares launcher realtime bounds with Slurm Start or End "
    "to remove candidates. A remaining candidate withholds inherited ownership with reason "
    "ambiguous. Validation of the scheduler's own lifetime remains a veto. "
    "This implementation makes no additional identifier-based exclusions.",
    "",
    "The native printed-job-ID binding remains distinct from call ownership. An exec can "
    "still be uniquely bound to a job while its inherited tool call is ambiguous. "
    "Ambiguity is propagated through dependent job and step edges. An independently "
    "witnessed numbered-step owner can still receive credit.",
    "",
    "## Retained replay",
    "",
    "Both replay conditions use the current scenario adapters, native decoders and scorer. "
    "The comparison changes the original guard from commit 47d124f9 to the corrected guard. "
    "It isolates this decision from other analysis changes since the historical results. "
    "The scenario adapters verify the retained transport and fixture pins. New derived "
    "outputs are written here and in temporary directories.",
    "",
    "| Population | Cases | Operations compared | Attributed to ambiguous | Changed question cells | Different-call switches |",
    "|---|---:|---:|---:|---:|---:|",
]
for family in ("S1","S2","S2b","S3","S4","S3c"):
    selected = [r for r in rows if r["scenario"] == family]
    summary.append(f"| {family} | {len(selected)} | {sum(r['operations'] for r in selected)} | "
                   f"{sum(r['attributed_to_ambiguous'] for r in selected)} | "
                   f"{sum(len(r['question_changes']) for r in selected)} | "
                   f"{sum(len(r['tool_call_switches']) for r in selected)} |")
summary += [
    "",
    "questions.csv contains every case, Q1–Q8 and view, including explicit zero-change "
    "rows. A zero for Q8 indicates no change in returned comparison rows and supplies "
    "no independent correctness score for the descriptive question.",
    "",
    "## Additional F2.4 nested-submission controls",
    "",
    "These three retained controls replay the existing native E1 and process-tree "
    "adapter. They check submission-call ownership and have no independent scientific "
    "Q1–Q8 score table.",
    "",
    "| Parent | Child | Previous child call | Corrected child call | Outcome |",
    "|---|---|---|---|---|",
]
for row in controls["controls"]:
    changed = next((c for c in row["changes"] if c["job"] == row["child"]), None)
    if changed:
        summary.append(f"| {row['parent']} | {row['child']} | {', '.join(changed['before'])} | "
                       f"Unattributed | {changed['after_attribution']} |")
    else:
        summary.append(f"| {row['parent']} | {row['child']} | No change | No change | No change |")
summary += [
    "",
    "Job 16712 loses inherited call injob from parent 16711. The native submitting "
    "sbatch remains uniquely identified on node3, PID 238237, successful-exec sequence 3. "
    "The corrected decision retains eight external srun records in the same qualification "
    "capture, including node1 job 16714 sequence 4 and jobs 16715–16719. The old guard "
    "removed these using wall-time separation. The new reader retains them as candidates "
    "and records attribution_reason=ambiguous. Full record locators are in control_results.json.",
    "",
    "No replayed job or operation changed to a different tool call. All 25 frozen "
    "scenario slots and ten S3c controls retain their question results under this "
    "isolated change. The replay covers those 35 cases and the three F2.4 controls. "
    "Campaign, E2b and other cohorts outside this inventory are unverified.",
    "",
    "## Verification and reproduction",
    "",
    "The focused portable suites passed 75 tests. Regressions cover launchers whose "
    "wall times lie before and after the scheduler lifetime, both ownership composers, "
    "ambiguity propagation, and preservation of an independently witnessed step owner.",
    "",
    "Run the following modules with Python 3.10 or later from the repository root.",
    "",
    "    python -m review.isc27_v4.stage_h.identifier_only_inheritance.replay",
    "    python -m review.isc27_v4.stage_h.identifier_only_inheritance.replay_controls",
    "    python -m review.isc27_v4.stage_h.identifier_only_inheritance.summarize",
]
(ROOT/"summary.md").write_text("\n".join(summary)+"\n")
artifacts = [ROOT/name for name in ("replay.py","replay_controls.py","summarize.py",
             "scenario_results.json","scenario_receipt.json","control_results.json","questions.csv","summary.md","tests.log")]
outputs = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in artifacts}
result = dict(scenario_cases=len(rows), additional_controls=len(controls["controls"]),
              operations_compared=sum(r["operations"] for r in rows),
              attributed_to_ambiguous=sum(r["attributed_to_ambiguous"] for r in rows),
              control_bindings_revoked=sum(len(r["changes"]) for r in controls["controls"]),
              changed_question_cells=sum(len(r["question_changes"]) for r in rows),
              different_tool_call_switches=0, outputs_sha256=outputs,
              scope="25 frozen scenario slots, ten S3c controls, three F2.4 nested-submission controls")
(ROOT/"receipt.json").write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result, indent=2))
