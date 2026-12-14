"""Replay the three retained F2.4 nested-submission controls without new captures."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from src.ambit import isc_campaign_v4_normalize as normalizer
from review.isc27_v4.stage_h.scoped_inheritance.replay import baseline_ownership

OUT = Path(__file__).resolve().parent
SOURCE = Path("review/isc27_v4/stage_campaign/scorer_v5/f24/calls.py")


def replay(baseline=None):
    source = SOURCE.read_text()
    # Keep the retained adapter's source and hash checks, suppress its historical output writes.
    source = source[:source.index('(HERE/\'calls.json\').write_text')]
    namespace = {"__file__": str(SOURCE.resolve())}
    with patch.object(normalizer, "link_submissions", baseline["link_submissions"] if baseline else normalizer.link_submissions):
        exec(compile(source, str(SOURCE), "exec"), namespace)
    return namespace["results"]


def main():
    baseline, baseline_pins = baseline_ownership()
    before = replay(baseline)
    after = replay()
    rows = []
    for old, new in zip(before, after, strict=True):
        changes = []
        switches = []
        for job in old["links"].keys() | new["links"].keys():
            left, right = old["links"].get(job, []), new["links"].get(job, [])
            if left and right and left != right:
                switches.append(dict(job=job, before=left, after=right))
            if left != right:
                changes.append(dict(job=job, before=left, after=right,
                                    after_attribution="ambiguous" if left and not right else "unique",
                                    question="Q3 submission ownership",
                                    bindings=[b for b in new["bindings"] if b["job"] == job]))
        rows.append(dict(parent=old["parent"], child=old["child"], changes=changes,
                         tool_call_switches=switches, inputs_sha256=old["pins"]))
    result = dict(baseline_sha256=baseline_pins, adapter=str(SOURCE), adapter_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                  controls=rows, tool_call_switches=sum(len(r["tool_call_switches"]) for r in rows),
                  question_scope="Binding controls only; no independent scientific Q1-Q8 rescore")
    (OUT/"control_results.json").write_text(json.dumps(result, indent=2)+"\n")
    print(json.dumps({r["child"]:len(r["changes"]) for r in rows}))
    assert any(c["job"] == "16712" and c["after"] == ["injob"] for r in rows for c in r["changes"])
    if result["tool_call_switches"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
