"""Draw the new campaign once. Replay the saved random bits to verify every assignment."""
import argparse
from collections import Counter
import json
from pathlib import Path
import secrets

WORKFLOWS = ("noaa", "lammps", "gr4j")
SCHEDULE = Path(__file__).with_name("schedule.json")


def schedule(bits: str) -> dict:
    if len(bits) != 15 or set(bits) - {"0", "1"}:
        raise ValueError("Expected 15 fair bits")
    slots = {}
    for index in range(10):
        for column, workflow in enumerate(WORKFLOWS):
            bit = int(bits[3 * (index // 2) + column]) ^ (index % 2)
            identifier = f"h-v4-{workflow}-{11 + index:02d}"
            slots[identifier] = dict(round=index + 1, workflow=workflow, cohort=("plain", "variant")[bit])
    counts = Counter((s["workflow"], s["cohort"]) for s in slots.values())
    assert len(slots) == 30 and len(counts) == 6 and set(counts.values()) == {5}
    return dict(campaign="post-pilot", bits=bits, bit_order=WORKFLOWS,
                method="One independent fair bit per workflow per two consecutive rounds",
                slots=slots)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("draw", "verify"))
    args = parser.parse_args()
    if args.action == "draw":
        with SCHEDULE.open("x") as stream:
            json.dump(schedule(format(secrets.randbits(15), "015b")), stream, indent=2)
            stream.write("\n")
    else:
        saved = json.loads(SCHEDULE.read_bytes())
        assert json.loads(json.dumps(schedule(saved["bits"]))) == saved
        print("Verified 30 slots, five plain and five variant for each workflow.")
