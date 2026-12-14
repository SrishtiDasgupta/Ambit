"""Publish per-case and per-question changes from the retained offline replay."""
from collections import Counter
import csv
import hashlib
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
receipt = json.loads((ROOT/"scenario_receipt.json").read_text())
controls = json.loads((ROOT/"control_results.json").read_text())
rows = receipt["reports"]
assert not receipt["failures"]
assert not receipt["tool_call_switches"] and not controls["tool_call_switches"]

changes_path = ROOT/"operation_changes.jsonl.gz"
if any("operation_changes" in row for row in rows):
    with changes_path.open("wb") as target, gzip.GzipFile(fileobj=target, mode="wb", mtime=0) as stream:
        for row in rows:
            changes = row.pop("operation_changes", [])
            transitions = Counter(c["before"]["attribution"]+" -> "+c["after"]["attribution"] for c in changes)
            row["operation_change_count"] = len(changes)
            row["operation_status_changes"] = dict(transitions)
            for change in changes:
                stream.write((json.dumps(dict(case=row["case"], scenario=row["scenario"], **change),
                                         separators=(",",":"))+"\n").encode())
    (ROOT/"scenario_results.json").write_text(json.dumps(rows, indent=2)+"\n")
    (ROOT/"scenario_receipt.json").write_text(json.dumps(receipt, indent=2)+"\n")

with (ROOT/"questions.csv").open("w", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["scenario", "case", "question", "view", "changed_cells"])
    for row in rows:
        counts = Counter((c["question"], c["view"]) for c in row["question_changes"])
        for question in (f"Q{i}" for i in range(1,9)):
            for view in ("V1", "V2", "V3", "V4", "AMBIT"):
                writer.writerow([row["scenario"], row["case"], question, view, counts[question,view]])

summary = [
    "# Step-scoped inherited attribution",
    "",
    "Verified batch-step descendants inherit from the allocation owner independently of "
    "outside launchers. The verified chain must reach the batch script created by "
    "slurmstepd and share its leaf cgroup. Numbered-step submitters require a witnessed "
    "step launcher, cross-checked against Slurm SrunHost:Pid and its receipt. A launcher "
    "inside the job tree inherits through that tree. An outside launcher uses its own "
    "witnessed call. An unidentified launcher leaves the edge unknown.",
    "",
    "No launcher wall-time or Slurm Start/End comparison participates in this inheritance "
    "decision. Existing process-generation and lifecycle reconstruction is reused. "
    "outside_launches is retained as a diagnostic inventory with no timestamp checks.",
    "",
    "## Retained replay",
    "",
    "Both replay conditions use the same current scenario adapters, native decoders and scorer. "
    "The comparison uses the preceding conservative ownership functions and Q3 projection, saved in the baseline source files, against the corrected scope rule. "
    "It isolates this decision from other analysis changes since the historical results. "
    "The scenario adapters verify the retained transport and fixture pins. New derived "
    "outputs are written here and in temporary directories.",
    "",
    "| Population | Cases | Operations compared | Unknown to attributed | Changed question cells | Different-call switches |",
    "|---|---:|---:|---:|---:|---:|",
]
for family in ("S1","S2","S2b","S3","S4","S3c"):
    selected = [r for r in rows if r["scenario"] == family]
    summary.append(f"| {family} | {len(selected)} | {sum(r['operations'] for r in selected)} | "
                   f"{sum(r['ambiguous_to_attributed'] for r in selected)} | "
                   f"{sum(len(r['question_changes']) for r in selected)} | "
                   f"{sum(len(r['tool_call_switches']) for r in selected)} |")
summary += [
    "",
    "questions.csv contains every case, Q1–Q8 and view, including explicit zero-change "
    "rows. A zero for Q8 indicates no change in returned comparison rows and supplies "
    "no independent correctness score for the descriptive question.",
    "",
    "## Operation status changes",
    "",
    "| Case | Status transition | Operations |",
    "|---|---|---:|",
]
for row in rows:
    for transition, count in row.get("operation_status_changes", {}).items():
        summary.append(f"| {row['case']} | {transition} | {count} |")
summary += [
    "",
    "These status changes retain a null call. Missing numbered-step launcher mappings "
    "are explicitly classified as ambiguous rather than the earlier unresolved label. "
    "Every changed operation, its original and corrected status, and its raw evidence "
    "locator is retained in operation_changes.jsonl.gz.",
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
        summary.append(f"| {row['parent']} | {row['child']} | {', '.join(changed['before']) or 'Unattributed'} | "
                       f"{', '.join(changed['after']) or 'Unattributed'} | {changed['after_attribution']} |")
    else:
        summary.append(f"| {row['parent']} | {row['child']} | No change | No change | No change |")
summary += [
    "",
    "Job 16712 resolves to call injob from parent 16711. The native submitting sbatch "
    "is on node3, PID 238237, successful-exec sequence 3. Its verified batch-origin "
    "chain reaches slurm_script in the same leaf cgroup. Outside numbered-step "
    "launchers therefore do not veto this batch-step ancestry. Full record locators "
    "are in control_results.json.",
    "",
    "The portable external-srun --jobid control without an identified step launcher "
    "and the adopted-SSH ancestry control remain unknown. An external launcher with "
    "a verified receipt receives its own call, as tested separately from the missing "
    "receipt control. These are portable reader controls, not new live captures.",
    "",
    "No replayed job or operation changed to a different tool call. All 25 frozen "
    "scenario slots and ten S3c controls retain their question results under this "
    "isolated change. The replay covers those 35 cases and the three F2.4 controls. "
    "Campaign, E2b and other cohorts outside this inventory are unverified.",
    "",
    "## Verification and reproduction",
    "",
    "The focused portable suites passed 83 tests. Regressions cover verified batch ancestry despite external launchers, "
    "internal and external numbered-step launchers, missing step receipts, adopted SSH, "
    "ambiguity propagation and the Q3 submission projection.",
    "",
    "Run the following modules with Python 3.10 or later from the repository root.",
    "",
    "    python -m review.isc27_v4.stage_h.scoped_inheritance.replay",
    "    python -m review.isc27_v4.stage_h.scoped_inheritance.replay_controls",
    "    python -m review.isc27_v4.stage_h.scoped_inheritance.summarize",
]
(ROOT/"summary.md").write_text("\n".join(summary)+"\n")
artifacts = [ROOT/name for name in ("replay.py","replay_controls.py","summarize.py",
             "scenario_results.json","scenario_receipt.json","control_results.json","questions.csv","summary.md","tests.log","baseline_guard.py","baseline_ownership.py","baseline_q3.py","operation_changes.jsonl.gz")]
outputs = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in artifacts}
result = dict(scenario_cases=len(rows), additional_controls=len(controls["controls"]),
              operations_compared=sum(r["operations"] for r in rows),
              attributed_to_ambiguous=sum(r["attributed_to_ambiguous"] for r in rows),
              ambiguous_to_attributed=sum(r["ambiguous_to_attributed"] for r in rows),
              control_bindings_changed=sum(len(r["changes"]) for r in controls["controls"]),
              changed_question_cells=sum(len(r["question_changes"]) for r in rows),
              operation_status_changes=dict(sum((Counter(r.get("operation_status_changes", {})) for r in rows), Counter())),
              different_tool_call_switches=0, outputs_sha256=outputs,
              scope="25 frozen scenario slots, ten S3c controls, three F2.4 nested-submission controls")
(ROOT/"receipt.json").write_text(json.dumps(result, indent=2)+"\n")
print(json.dumps(result, indent=2))
