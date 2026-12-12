"""Reproduce the accepted clock sensitivity on retained controls without changing pilot packets."""
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROUND = HERE.parents[1] / "round3"
sys.path.insert(0,str(HERE.parents[4]))
from src.ambit.isc_campaign_q2_clock import synchronized_projection

source = runpy.run_path(str(ROUND / "analysis/q2_clock.py"))["source"]
expected = json.loads((ROUND / "analysis/q2-clock.json").read_bytes())
result = {}
for slot, stored in expected.items():
    calls, ops = source(ROUND / slot)
    packet = json.loads((ROUND / slot / "packet.json").read_bytes())
    actual = synchronized_projection(calls, ops, set(packet["jobs_submitted"]))
    if json.loads(json.dumps(actual)) != stored:
        raise ValueError(f"{slot}: different fields: {[k for k in actual if json.loads(json.dumps(actual[k]))!=stored[k]]}")
    result[slot] = dict(pairs=len(actual["pairs"]), latest=sum(r["latest_observed_producer"] for r in actual["pairs"]))
print(json.dumps(result, indent=2))
