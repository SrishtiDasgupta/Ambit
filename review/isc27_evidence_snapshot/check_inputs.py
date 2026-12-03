"""Reconcile scientific starting conditions against the frozen assignment plans."""
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from verify import require, rows

# Field names come from each workflow's original plan schema.
FIELDS = {
    "noaa": ("fixture_pins", "reference_pins"),
    "heat": ("fixture", "scientific"),
    "trajectory": ("initial_sha256", "application_sha256", "frames_sha256",
                   "counts_sha256", "checker_sha256", "reference_sha256", "runtime_pins"),
    "ensemble": ("forcing_sha256", "forcing_bytes", "converted_sha256", "checker_sha256",
                 "reference_sha256", "members"),
}


def check_inputs():
    groups = defaultdict(list)
    for row in rows("COHORT_MANIFEST.csv"):
        plan_bytes = Path(row["plan"]).read_bytes()
        require(hashlib.sha256(plan_bytes).hexdigest() == row["plan_sha256"], row["plan"])
        plan = json.loads(plan_bytes)
        scientific_fields = {s: plan[s] for s in FIELDS[row["workflow"]]}
        key = row["workflow"], row["experiment_version"]
        groups[key].append((row["trial_id"], scientific_fields))
    result = []
    for (workflow, edition), entries in sorted(groups.items()):
        reference = entries[0][1]
        for trial, fields in entries:
            require(fields == reference, (trial, "different initial scientific pins"))
        result.append(dict(workflow=workflow, edition=edition, trial_ids=[t for t, _ in entries],
                           scientific_plan_fields=reference))
    return result


if __name__ == "__main__":
    print(json.dumps(check_inputs(), indent=2, sort_keys=True))
