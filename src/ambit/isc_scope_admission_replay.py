"""Reevaluate the 15 accepted Stage E assignments without changing their evidence."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from . import isc_scope_s1_review, isc_scope_s2_review
from .isc_e1_native import binding_for, submission_witnesses
from .isc_scope_acceptance import canonical_answers, canonical_bytes, pin
from .isc_scope_campaign_review import entities
from .isc_scope_replay_source import read_transport
from .isc_transitive_scope import decide
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout


def review_accepted(root: Path, previous: Path) -> dict:
    ledger = json.loads((previous / "attempts.json").read_bytes())["rows"]
    rows = []
    for attempt in ledger:
        if attempt["action"] != "accept":
            continue
        slot = attempt["slot"]
        key = slot if attempt["attempt"] == 1 else f"{slot}-r2"
        is_noaa = slot.startswith("s1-")
        prefix = "s1" if is_noaa else "s2"
        saved = json.loads((root / f"{slot}-review.json").read_bytes())
        replay = (isc_scope_s1_review if is_noaa else isc_scope_s2_review).review(root, key)
        run = dict(saved["run"], scenario="S1" if is_noaa else "S2b" if slot.startswith("s2b-") else "S2")
        roles = entities([run])
        scores_equal = canonical_bytes(canonical_answers(saved["answers"], roles)) == canonical_bytes(
            canonical_answers(replay["answers"], roles))
        wrappers = {host: json.loads(json.loads((root / f"{prefix}-{key}-result-{host}.json").read_bytes())["stdout"])
                    for host in isc_scope_s1_review.NODES}
        path = root / f"{prefix}-{key}-replay-white-lion-login.tar.gz"
        digest = attempt["archives_sha256"][str(path)]
        source = read_transport(path, expected_host="white-lion-login", expected_job=None,
                                expected_transport_sha256=digest)
        profile = json.loads(source.members["capture-profile.json"])
        native = decode_successful_exec_with_stdout(source.members["success/events.jsonl"])
        evidence = list(submission_witnesses(native))
        decisions = {}
        for role, job in attempt["jobs"].items():
            snapshots = [wrapper["live_scheduler"] if is_noaa else wrapper["scopes"][role]["live_scheduler"]
                         for wrapper in wrappers.values()]
            if any(row != snapshots[0] for row in snapshots):
                # Query state can change as a job starts or completes. Identity fields cannot.
                stable = [{k: v for k, v in row.items() if k != "state"} for row in snapshots]
                if any(row != stable[0] for row in stable):
                    raise ValueError(f"{slot} {job}: captured scheduler identities differ")
            binding = binding_for(snapshots[0], [proof for observed, proof in evidence if observed == job],
                                  allow_wait=True)
            decisions[job] = decide(job, [(profile["observed_cgroup"], binding)], {})
        rows.append(dict(slot=slot, attempt=attempt["attempt"], jobs=attempt["jobs"], decisions=decisions,
            archive_sha256=digest, admission_equal=all(row["admitted"] for row in decisions.values()),
            bindings_equal=saved["worker_admission"] == replay["worker_admission"], canonical_scores_equal=scores_equal))
    if len(rows) != 15:
        raise ValueError("the accepted Stage E replay population differs")
    return dict(rows=rows, rerun_slots=[row["slot"] for row in rows
                if not all(row[name] for name in ("admission_equal", "bindings_equal", "canonical_scores_equal"))])


if __name__ == "__main__":
    result = review_accepted(Path(sys.argv[1]), Path(sys.argv[2]))
    destination = Path(sys.argv[3])
    (destination / "admission_replay.json").write_bytes(canonical_bytes(result))
    lines = ["# Offline admission replay", "", "| Slot | Recorded job IDs | Admission | Worker bindings | Canonical scores |",
             "| --- | --- | --- | --- | --- |"]
    for row in result["rows"]:
        values = [row["slot"], ", ".join(row["jobs"].values())]
        values.extend("Identical" if row[key] else "Changed" for key in
                      ("admission_equal", "bindings_equal", "canonical_scores_equal"))
        lines.append("| " + " | ".join(values) + " |")
    (destination / "admission_replay.md").write_text("\n".join(lines) + "\n")
