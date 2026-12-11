"""Compare the retained F2.4 qualification against the same Q1 and Q2 scorer."""
from __future__ import annotations

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

BEFORE = Path("review/isc27_v4/stage_campaign/analysis_f25/qualification-recheck.raw.json.gz")


def by_question(result: dict, route: str, question: str) -> dict:
    return {(row["view"], json.dumps(row["unit"], sort_keys=True)): row
            for row in result["scoring"][route]["score"]["rows"] if row["question"] == question}


def emit(after: Path, destination: Path) -> None:
    raw_before, raw_after = BEFORE.read_bytes(), after.read_bytes()
    old, new = json.loads(gzip.decompress(raw_before)), json.loads(raw_after)
    fields = ("outcome", "label", "value", "truth", "agreement")
    cell_changes, details = [], []
    for route in sorted(old["scoring"]):
        for question in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"):
            a, b = [by_question(doc, route, question) for doc in (old, new)]
            views = {view for view, unit in a.keys() | b.keys()}
            for view in sorted(views):
                keys = [key for key in a.keys() | b.keys() if key[0] == view]
                left = Counter(a[key]["outcome"] for key in keys if key in a)
                right = Counter(b[key]["outcome"] for key in keys if key in b)
                changed = []
                for key in sorted(keys):
                    prior = {field: a[key][field] for field in fields} if key in a else None
                    current = {field: b[key][field] for field in fields} if key in b else None
                    if prior != current:
                        changed.append(dict(unit=json.loads(key[1]), before=prior, after=current))
                if changed:
                    details.extend(dict(row, workflow=route, question=question, view=view) for row in changed)
                    cell_changes.append(dict(workflow=route, question=question, view=view,
                                             before=dict(left), after=dict(right), changed_units=len(changed)))
    receipt = dict(original=str(BEFORE), original_sha256=sha256(raw_before).hexdigest(),
                   original_format="gzip", replay_sha256=sha256(raw_after).hexdigest(), changed_cells=cell_changes,
                   answers=details)
    (destination / "qualification-comparison.json").write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n")
    (destination / "qualification-rescore.json.gz").write_bytes(gzip.compress(raw_after, mtime=0))


if __name__ == "__main__":
    emit(Path(sys.argv[1]), Path(sys.argv[2]))
