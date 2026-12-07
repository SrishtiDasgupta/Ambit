"""Publish the F2 scheduler admission proofs and the current site configuration."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_attempts import attempt_key
from .isc_scope_s1_review import NODES


def publish(root: Path, destination: Path, disk: Path, prior: Path) -> None:
    rows = json.loads((destination / "live_attempts/attempts.json").read_bytes())["rows"]
    admissions = []
    for row in rows:
        if row["action"] != "accept":
            continue
        key = attempt_key(row["slot"], row["attempt"], "-f2")
        for host in NODES:
            path = root / f"s2-{key}-result-{host}.json"
            raw = path.read_bytes()
            child = json.loads(json.loads(raw)["stdout"])["scopes"]["child"]
            admission = child["submission_admission"]
            if (not admission["admitted"] or admission["chain"] != [row["jobs"]["parent"], row["jobs"]["child"]]
                    or not child["terminal"]["capture_lifecycle_complete"]):
                raise ValueError(f"{key} {host}: the independent admission proof is incomplete")
            snapshot = child["live_scheduler"]
            label = admission["binding"].get("dependency_status")
            expected = ("cleared by scheduler; matched submission evidence" if snapshot["dependency"] is None
                        else "matched submission evidence")
            if label != expected:
                raise ValueError(f"{key} {host}: the dependency status differs from the live snapshot")
            admissions.append(dict(slot=row["slot"], attempt=row["attempt"], host=host, job=row["jobs"]["child"],
                                   live_scheduler=snapshot, submission_admission=admission,
                                   result_path=str(path), result_sha256=pin(raw)))
    if len(admissions) != 20:
        raise ValueError("S3 admissions must cover all five continuations and four workers")
    (destination / "s3_admission.json").write_bytes(canonical_bytes(dict(rows=admissions)))
    original = (prior / "slurm_conf_sha256.json").read_bytes()
    archive = json.loads((prior / "slurm_conf_current.json").read_bytes())
    config = []
    for baseline in archive["rows"]:
        host = baseline["host"]
        path = disk / f"{host}.json"
        raw = path.read_bytes()
        inventory = json.loads(raw)
        live = inventory["slurm"]
        verified = live["sha256"] == baseline["sha256"] and "Contain" in live["effective_flags"]
        config.append(dict(host=host, **live, same_after_contain=verified, inventory_sha256=pin(raw),
                           measured_utc=inventory["measured_utc"]))
    (destination / "slurm_conf_sha256.json").write_bytes(original)
    (destination / "slurm_conf_current.json").write_bytes(canonical_bytes(dict(
        original_change_sha256=pin(original), rows=config)))


if __name__ == "__main__":
    publish(*(Path(value) for value in sys.argv[1:]))
