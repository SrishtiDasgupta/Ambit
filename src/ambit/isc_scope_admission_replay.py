"""Reevaluate accepted assignments from pinned captures and scheduler inputs."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from . import isc_scope_s1_review, isc_scope_s2_review, isc_scope_s4_review
from .isc_e1_native import binding_for, submission_witnesses
from .isc_scope_acceptance import canonical_answers, canonical_bytes, pin
from .isc_scope_campaign_review import entities
from .isc_scope_replay_source import read_transport
from .isc_transitive_scope import decide
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout


def review_accepted(root: Path, previous: Path, *, stage_f2: bool = False) -> dict:
    ledger = json.loads((previous / "attempts.json").read_bytes())["rows"]
    historical = {}
    if stage_f2:
        reference = (previous / "admission_replay.json").read_bytes()
        if pin(reference) != json.loads((previous / "receipt.json").read_bytes())["outputs_sha256"]["admission_replay.json"]:
            raise ValueError("the Stage F admission replay was changed")
        historical = {row["slot"]: row["decisions"] for row in json.loads(reference)["rows"]}
    rows = []
    for attempt in ledger:
        if attempt["action"] != "accept":
            continue
        slot = attempt["slot"]
        if stage_f2 and slot.startswith("s3-"):
            continue
        detached = slot.startswith("s4-")
        key = slot + ("-f1" if detached else "") + ("-r2" if attempt["attempt"] == 2 else "")
        single_job = slot.startswith(("s1-", "s4-"))
        prefix = "s1" if single_job else "s2"
        saved_bytes = (root / f"{slot}-review.json").read_bytes()
        if stage_f2 and pin(saved_bytes) != attempt["attempt_review_sha256"]:
            raise ValueError(f"{slot}: the previously accepted scoring receipt differs")
        saved = json.loads(saved_bytes)
        reader = isc_scope_s4_review if detached else isc_scope_s1_review if single_job else isc_scope_s2_review
        replay = reader.review(root, key)
        run = dict(saved["run"], scenario="S4" if detached else "S1" if single_job else "S2b" if slot.startswith("s2b-") else "S2")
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
        matches_archived = True
        for role, job in attempt["jobs"].items():
            snapshots = [wrapper["live_scheduler"] if single_job else wrapper["scopes"][role]["live_scheduler"]
                         for wrapper in wrappers.values()]
            if any(row != snapshots[0] for row in snapshots):
                # Query state can change as a job starts or completes. Identity fields cannot.
                stable = [{k: v for k, v in row.items() if k != "state"} for row in snapshots]
                if any(row != stable[0] for row in stable):
                    raise ValueError(f"{slot} {job}: captured scheduler identities differ")
            binding = binding_for(snapshots[0], [proof for observed, proof in evidence if observed == job],
                                  allow_wait=True)
            decisions[job] = decide(job, [(profile["observed_cgroup"], binding)], {})
            if detached:
                matches_archived &= all(wrapper["submission_admission"] == decisions[job] for wrapper in wrappers.values())
        if stage_f2 and not detached:
            matches_archived = historical[slot] == decisions
        rows.append(dict(slot=slot, attempt=attempt["attempt"], jobs=attempt["jobs"], decisions=decisions,
            archive_sha256=digest, admission_equal=matches_archived and all(row["admitted"] for row in decisions.values()),
            bindings_equal=saved["worker_admission"] == replay["worker_admission"], canonical_scores_equal=scores_equal))
    if len(rows) != (20 if stage_f2 else 15):
        raise ValueError("the accepted Stage E replay population differs")
    return dict(rows=rows, rerun_slots=[row["slot"] for row in rows
                if not all(row[name] for name in ("admission_equal", "bindings_equal", "canonical_scores_equal"))])


if __name__ == "__main__":
    result = review_accepted(Path(sys.argv[1]), Path(sys.argv[2]), stage_f2="--stage-f2" in sys.argv[4:])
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
