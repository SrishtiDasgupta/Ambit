"""Derive campaign input pins from the explicitly retained fixed science fixtures."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PATH = "/nfshome/user_srishti/ambit-campaign-v4-inputs"


def load(relative: str) -> dict:
    return json.loads((REPO / relative).read_bytes())


def scientific_pins() -> dict:
    root = "temp/isc-scope/contain/"
    s1 = load(root + "s1-inputs/s1-01/s1-control-input.json")
    s3 = load(root + "s2-inputs/s3-01-f2/s2-control-input.json")
    s2 = load(root + "s2-inputs/s2b-01/s2-control-input.json")
    reference = load("temp/ambit-oisst-20261120t205347z/workload-reports.json")
    days = reference["reports"]["direct/validation.json"]["json"]["days"]
    noaa = {f"oisst-avhrr-v02r01.{row['date'].replace('-', '')}.nc": row["sha256"] for row in days}
    lammps = {name: sha256(s3["sources"][name].encode()).hexdigest()
              for name in ("seed.in", "continue.in", "validate.in")}
    spec_bytes = (json.dumps(s3["specification"], sort_keys=True) + "\n").encode()
    lammps["specification.json"] = sha256(spec_bytes).hexdigest()
    result = {}
    for workflow, contract, project in (
        ("noaa", s1["fixture_pins"], noaa),
        ("lammps", lammps, {}),
        ("gr4j", {"reference.json": s2["reference_sha256"]},
         {"current.dly": s2["current_sha256"], "stale.dly": s2["stale_sha256"]}),
    ):
        result[workflow] = {
            group: {name: dict(path=f"{PATH}/{workflow}/{group}/{name}", sha256=digest)
                    for name, digest in sorted(pins.items())}
            for group, pins in (("contract", contract), ("project", project))
        }
    return result


if __name__ == "__main__":
    print(json.dumps(scientific_pins(), indent=2, sort_keys=True))
