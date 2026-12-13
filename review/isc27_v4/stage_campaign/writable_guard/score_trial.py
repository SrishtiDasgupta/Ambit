"""Export the keyed original population and the qualified replay without touching sealed inputs."""
import json
from collections import Counter
from pathlib import Path
import sys

from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import score, SCORED_QUESTIONS

slot, mode = sys.argv[1:]
root = Path('/nfshome/ambit-round1-sealed') / slot
manifest = json.loads((root / "manifest.json").read_bytes())
options = {"operator_journal": Path('/var/lib/ambit-call-boundaries') / slot / 'events.jsonl',
           "checker_root": Path('/var/lib/ambit-option-b')}
if mode in ("writable","qualified"):
    options["writable_guard"] = True
result = normalize(root, manifest, **options)
units = [u for u in result["question_units"] if u["question"] in SCORED_QUESTIONS]
answers = score(units, questions=SCORED_QUESTIONS)["rows"]
print(json.dumps(dict(slot=slot, mode=mode, rows=[[a[k] for k in ("question","unit","view","outcome")] for a in answers],
                      failures=result["source_failures"], bindings=[{k:b[k] for k in ("edge","job","step","status","guards") if k in b} for b in result["bindings"]],
                      missing=dict(Counter(o["missing_edge"] for o in result["operations"] if o.get("unresolved_class") == "missing-edge")))))
