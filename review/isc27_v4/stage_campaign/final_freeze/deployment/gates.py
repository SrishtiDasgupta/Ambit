"""Shared prospective schedule, closure and reader-result checks."""
import hashlib
import json
from pathlib import Path
import sys


def assignment(schedule: dict, slot: str) -> tuple[dict, str]:
    slots = schedule["slots"]
    order = [f"h-v4-{flow}-{suffix}" for suffix in range(61, 71) for flow in ("noaa", "lammps", "gr4j")]
    if schedule["campaign"] != "delegation-natural" or set(slots) != set(order) or slot not in slots:
        raise ValueError("Unexpected campaign or slot set")
    idx = order.index(slot)
    entry = slots[slot]
    if entry["round"] != idx // 3 + 1 or entry["workflow"] != slot.split("-")[2] or entry["cohort"] not in ("plain", "variant"):
        raise ValueError("Invalid logical round or assignment")
    return entry, order[idx - 1] if idx else "h-v4-gr4j-52"


def approve(schedule: dict, slot: str, packet: dict) -> None:
    if slot == "h-v4-gr4j-52":
        entry = schedule["prior_closed"][slot]
    else:
        entry, _ = assignment(schedule, slot)
    reviewed = schedule.get("reviewed_stop", {})
    accepted_stop = (reviewed.get("slot")==slot and reviewed.get("events")==packet["stop_events"]
                     and reviewed.get("packet_sha256")==hashlib.sha256(json.dumps(packet,sort_keys=True,separators=(",",":")).encode()).hexdigest())
    if (packet["trial"] != slot or any(packet[k] != entry[k] for k in ("workflow", "cohort"))
            or (packet["stop_events"] and not accepted_stop) or packet["controller_rc"] != 0):
        raise ValueError("Closure or assignment requires review")
    for key in ("archives", "transcript", "shell_receipts", "provider", "slurm", "proxy"):
        if packet["closure"].get(key, {}).get("complete") is not True:
            raise ValueError(f"Incomplete closure: {key}")


def project_result(decoded: dict, scores: dict) -> dict:
    projection = decoded["q2_synchronised_clock_v4"]
    if not isinstance(projection, dict):
        raise ValueError("Missing synchronised-clock projection")
    return dict(questions=scores, q2_synchronised_clock_v4=projection)


if __name__ == "__main__":
    schedule = json.loads(Path(sys.argv[1]).read_bytes())
    entry, previous = assignment(schedule, sys.argv[2])
    if len(sys.argv) == 4:
        approve(schedule, sys.argv[2], json.loads(Path(sys.argv[3]).read_bytes()))
    print(previous)
