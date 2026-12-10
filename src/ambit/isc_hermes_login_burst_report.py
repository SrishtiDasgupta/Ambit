"""Publish measured Hermes login arms with exact samples and block statistics."""
from __future__ import annotations

from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

from .isc_hermes_login_burst import CATEGORIES, ORDER, commands, summarize
from .isc_f2_restoration_check import CONFIG_PIN

DEST = Path("review/isc27_v4/stage_h/hermes_login_burst")
EXPECT = Counter(row[0] for row in commands(1000))


def publish(path: Path, smoke: Path) -> None:
    report = json.loads(path.read_bytes())
    arms = report["arms"]
    expected = [(block, pos, mode) for block in range(1, 7) for pos, mode in enumerate(ORDER, 1)]
    if [(arm["block"], arm["position"], arm["mode"]) for arm in arms] != expected:
        raise ValueError("the measured arm matrix is incomplete or differs")
    if any(report[phase]["restored_configuration_sha256"] != CONFIG_PIN for phase in ("before", "after")):
        raise ValueError("the measured run did not preserve the F2 configuration")
    for arm in arms:
        if "error" in arm:
            continue
        if Counter(call["category"] for call in arm["calls"]) != EXPECT or any(
                call["exit_code"] != 0 or call["latency_ns"] <= 0 for call in arm["calls"]):
            raise ValueError("retained calls do not match the fixed command mix")
    stats = summarize(arms)
    result = []
    for category in ("end_to_end", *CATEGORIES):
        summary = stats[category]
        raw_by_mode = {}
        by_block = {}
        for mode in ("off", "default"):
            samples = []
            for arm in arms:
                if arm["mode"] != mode or "error" in arm:
                    continue
                values = ([arm["total_ns"]] if category == "end_to_end" else
                          [call["latency_ns"] for call in arm["calls"] if call["category"] == category])
                by_block.setdefault(arm["block"], {"off": [], "default": []})[mode].append(statistics.mean(values))
                samples.extend(value / 1e6 for value in values)
            if len(samples) >= 2:
                quartiles = statistics.quantiles(samples, n=4, method="inclusive")
                raw_by_mode[mode] = dict(count=len(samples), median_ms=statistics.median(samples),
                                         iqr_ms=[quartiles[0], quartiles[2]])
        absolute = {block: (statistics.mean(values["default"]) - statistics.mean(values["off"])) / 1e6
                    for block, values in by_block.items() if len(values["default"]) == len(values["off"]) == 2}
        result.append(dict(category=category, **summary, raw_by_mode=raw_by_mode, block_delta_ms=absolute))
    for locator, raw in (("measured-arms.json.gz", path.read_bytes()), ("smoke-passed.json.gz", smoke.read_bytes())):
        (DEST / locator).write_bytes(gzip.compress(raw, mtime=0))
    receipt = dict(configuration_sha256=CONFIG_PIN, arms=len(arms),
                   qualified_arms=sum("error" not in arm for arm in arms), assigned_commands=24000,
                   valid_commands=sum(len(arm.get("calls", [])) for arm in arms if "error" not in arm),
                   archives_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in DEST.glob("*.json.gz")})
    outputs = {"receipt.json": receipt, "results.json": result}
    for name, value in outputs.items():
        (DEST / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    publish(Path(sys.argv[1]), Path(sys.argv[2]))
