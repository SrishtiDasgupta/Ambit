"""Descriptive per-pair comparison for the expanded fixed-route overhead design."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean


def compare(design: dict, attempts: list[dict]) -> list[dict]:
    planned = [arm["id"] for route in design["routes"] for arm in route["arms"]]
    if len(set(planned)) != len(planned):
        raise ValueError("the overhead plan repeats an arm identity")
    by_id = {arm["id"]: arm for arm in attempts}
    if set(by_id) - set(planned) or len(by_id) != len(attempts):
        raise ValueError("unplanned or repeated arm receipts")
    observed_order = {item["id"]: index for index, item in enumerate(attempts)}
    results = []
    for route in design["routes"]:
        pairs = []
        arms = route["arms"]
        if len(arms) % 2:
            raise ValueError("planned arm is missing its pair")
        for a, b in zip(arms[::2], arms[1::2], strict=True):
            pair = a["pair"]
            order = ("ON", "OFF") if pair % 2 else ("OFF", "ON")
            if (pair != b["pair"] or a["order"] != 1 or b["order"] != 2 or (a["mode"], b["mode"]) != order
                    or pair != len(pairs) + 1):
                raise ValueError("the planned pairs do not alternate order")
            entries = [by_id.get(arm["id"]) for arm in (a, b)]
            valid = all(item and item["route"] == route["route"] and item["verified"] is True
                        and type(item["elapsed_ns"]) is int and item["elapsed_ns"] > 0 for item in entries)
            if valid:
                valid = observed_order[a["id"]] + 1 == observed_order[b["id"]]
            times = {arm["mode"]: item.get("elapsed_ns") if item else None for arm, item in zip((a, b), entries, strict=True)}
            percent = 100 * (times["ON"] - times["OFF"]) / times["OFF"] if valid else None
            pairs.append(dict(pair=pair, order=order, on_ns=times["ON"], off_ns=times["OFF"],
                              valid=valid, slowdown_percent=percent,
                              status="valid" if valid else "unstarted" if entries == [None, None] else "unmatched or invalid"))
        values = [pair["slowdown_percent"] for pair in pairs if pair["valid"]]
        results.append(dict(route=route["route"], pairs=pairs, valid_pairs=len(values),
                            mean_percent=mean(values) if values else None,
                            spread_percent=[min(values), max(values)] if len(values) >= 2 else None))
    return results


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("design", type=Path)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--attempts", type=Path)
    args = cli.parse_args()
    design = json.loads(args.design.read_bytes())
    attempts = json.loads(args.attempts.read_bytes()) if args.attempts else []
    report = {"routes": compare(design, attempts)}
    with args.destination.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, sort_keys=True)
        file.write("\n")


if __name__ == "__main__":
    main()
