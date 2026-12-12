"""Validate the prospective population before sending packets to the round reporter."""
import argparse
import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def select(schedule: dict, attempts: list[dict], deviations: dict) -> list[dict]:
    selected = {}
    seen = set()
    for packet in attempts:
        attempt = packet["trial"]
        slot = packet.get("assigned_slot", attempt)
        assignment = schedule.get(slot)
        if assignment is None or attempt in seen:
            raise ValueError(f"Unknown final assignment or duplicate attempt: {attempt}")
        seen.add(attempt)
        if (packet["workflow"], packet["cohort"]) != (assignment["workflow"], assignment["cohort"]):
            raise ValueError(f"Assignment mismatch for {attempt}")
        prior = selected.get(slot)
        if prior is None:
            if slot != attempt:
                raise ValueError(f"Missing original attempt for {slot}")
        else:
            decision = deviations.get(prior["trial"], {})
            if (decision.get("repeat_attempt") != attempt or decision.get("reason") != "setup-deviation"
                    or not decision.get("evidence") or not decision.get("expected") or not decision.get("observed")
                    or attempt in schedule):
                raise ValueError(f"Repeat lacks a documented setup deviation: {attempt}")
        selected[slot] = packet
    return [dict(selected[slot], trial=slot, attempt=selected[slot]["trial"]) for slot in schedule if slot in selected]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("round", type=int, choices=range(1, 11))
    parser.add_argument("packets", type=Path, help="Chronological final-campaign packet array")
    parser.add_argument("--deviations", type=Path, help="Operator adjudications keyed by attempt ID")
    args = parser.parse_args()
    slots = json.loads((HERE / "schedule.json").read_bytes())["slots"]
    packets = json.loads(args.packets.read_bytes())
    deviations = json.loads(args.deviations.read_bytes()) if args.deviations else {}
    selected = select(slots, packets, deviations)
    rows = [r for r in selected if slots[r["trial"]]["round"] == args.round]
    module = importlib.util.spec_from_file_location("rounds", HERE.parent / "readiness_round1/rounds.py")
    reporter = importlib.util.module_from_spec(module)
    module.loader.exec_module(reporter)
    result = reporter.report(rows, slots)
    result["protocol_by_trial"] = {r["trial"]: r.get("protocol", "cohort-walltime") for r in rows}
    result["attempt_ledger"] = [{"attempt": r["trial"], "assignment": r.get("assigned_slot",r["trial"]),
                                 "adjudication": deviations.get(r["trial"])} for r in packets
                                if slots[r.get("assigned_slot", r["trial"])]["round"] == args.round]
    print(json.dumps(result, indent=2))
