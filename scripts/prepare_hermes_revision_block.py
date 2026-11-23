"""Freeze the first revised NOAA A–D block after an independently qualified demonstration."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.ambit.common_agent_terminal import save_record
from src.ambit.hermes_revision_protocol import require_references


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demonstration", type=Path)
    args = parser.parse_args()
    raw = args.demonstration.read_bytes()
    receipt = json.loads(raw)
    design = receipt["design"]
    require_references("campaign", [receipt], design)
    plan = dict(schema="ambit.hermes-campaign/v0.3", design=design,
                qualification={receipt["run_id"]: sha256(raw).hexdigest()},
                assignments=[dict(profile=p, run_id=f"ambit-worker-profiles-noaa-rm{i:03d}")
                             for i,p in enumerate("ABDC", 1)],
                contrasts=dict(mount=["A-D","B-C"], archive=["A-B","D-C"]),
                outcome="independent eight-day NOAA checker",
                primary=["scientific completion per assignment","terminal proposals and components",
                         "accepted jobs","login staging transfers","worker scientific connections",
                         "worker opens by requested path and object"],
                coverage="retain all assignments and observed subtotals; report whole-trial totals only with full coverage",
                replace_failures=False, budget_seconds=1800)
    temp = ROOT / "temp"
    output = temp / "noaa-hermes-v03-block-001.json"
    if any((temp / a["run_id"]).exists() for a in plan["assignments"]):
        raise ValueError("revised assignment ID already exists")
    save_record(output, plan)
    print(sha256(output.read_bytes()).hexdigest(), output)


if __name__ == "__main__":
    main()
