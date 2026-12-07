"""Recompute paired block costs for isolated channels and original P3b profiles."""
from __future__ import annotations

import json
from pathlib import Path
import statistics
import sys

from .isc_perf_p3b_report import micro_summary, quartiles, read_block
from .isc_scope_acceptance import canonical_bytes, pin

OPERATIONS = ("pipe_read", "file_read", "tcp_send", "existing_open_close", "fork_exec_wait")


def paired_blocks(rows: list[dict], operations: tuple[str, ...]) -> list[dict]:
    groups = []
    for host in sorted({row["host"] for row in rows}):
        arms = sorted((row for row in rows if row["host"] == host), key=lambda row: row["index"])
        if [row["index"] for row in arms] != list(range(len(arms))) or len(arms) % 4:
            raise ValueError(f"{host}: missing or duplicate ABBA assignment")
        for index in range(0, len(arms), 4):
            block = arms[index:index + 4]
            mode = block[1]["mode"]
            if mode == "off" or [row["mode"] for row in block] != ["off", mode, mode, "off"]:
                raise ValueError(f"{host}: invalid ABBA block {index // 4 + 1}")
            for op in operations:
                values = [(row["operations"].get(op) or {}).get("median_ns") for row in block]
                valid = all(row["qualified"] and value is not None
                            for row, value in zip(block, values, strict=True))
                a, b, c, d = values
                paired = [b - a, c - d] if valid else []
                groups.append(dict(host=host, profile=mode, block=index // 4 + 1, operation=op, medians_ns=values,
                                   pairs_ns=paired, delta_ns=statistics.mean(paired) if paired else None,
                                   qualified=valid, steal_percent=[(r["steal"] or {}).get("percent") for r in block]))
    return groups


def channel_decision(rows: list[dict]) -> dict:
    by_op = {}
    for operation in OPERATIONS[:3]:
        values = {name: [r["delta_ns"] for r in rows if r["operation"] == operation and r["profile"] == name
                         and r["delta_ns"] is not None]
                  for name in sorted({r["profile"] for r in rows})}
        if len(values) != 5 or any(len(blocks) != 4 for blocks in values.values()):
            return dict(e1_dominant=None, reason="at least one prescribed comparison is incomplete")
        medians = {mode: statistics.median(items) for mode, items in values.items()}
        by_op[operation] = dict(medians=medians, e1_positive_in_all_blocks=min(values["success"]) > 0,
            e1_largest=all(medians["success"] > value for mode, value in medians.items() if mode != "success"))
    return dict(e1_dominant=all(by_op[op]["e1_positive_in_all_blocks"] and by_op[op]["e1_largest"]
                                and by_op[op]["medians"]["success"] >= 50 for op in OPERATIONS[:2]),
                by_operation=by_op)


def timing(path: Path, staged: Path, output: Path) -> None:
    raw = read_block(path, json.loads(staged.read_bytes()), isolation=True)
    paired = paired_blocks(raw, OPERATIONS)
    modes = sorted({row["profile"] for row in paired})
    summary = {}
    for operation in OPERATIONS:
        summary[operation] = {}
        for mode in modes:
            values = [row["delta_ns"] for row in paired if row["operation"] == operation and row["profile"] == mode
                      and row["delta_ns"] is not None]
            summary[operation][mode] = (dict(n=len(values), median=statistics.median(values),
                                              minimum=min(values), maximum=max(values)) if values else None)
    lines = ["Median block delta and observed range in ns per operation.", "",
             "| Operation | " + " | ".join(modes) + " |", "| --- | " + " | ".join("---:" for _ in modes) + " |"]
    for operation, details in summary.items():
        cells = [f"{v['median']:.1f} [{v['minimum']:.1f}, {v['maximum']:.1f}]" if v else "Unavailable"
                 for v in details.values()]
        lines.append("| " + " | ".join([operation, *cells]) + " |")
    lines.extend(["", "## Paired block deltas", "",
                  "| Channel | Operation | Block | First pair ns | Second pair ns | Block mean ns |",
             "| --- | --- | ---: | ---: | ---: | ---: |"])
    for row in paired:
        numbers = [*row["pairs_ns"], row["delta_ns"]] if row["qualified"] else [None] * 3
        lines.append("| " + " | ".join([row["profile"], row["operation"], str(row["block"]),
                                       *(f"{n:.1f}" if n is not None else "Unavailable" for n in numbers)]) + " |")
    output.with_suffix(".md").write_text("# Outside-scope channel timings\n\n" + "\n".join(lines) + "\n")
    output.write_bytes(canonical_bytes(dict(arms=raw, rows=paired, summary=summary, decision=channel_decision(paired),
                                           inputs_sha256={str(p): pin(p.read_bytes()) for p in (path, staged)})))


def historical(stage_f: Path, stage_f2: Path, output: Path) -> None:
    results = {}
    for stage in (stage_f, stage_f2):
        data = (stage / "p3b/arms.json").read_bytes()
        if pin(data) != json.loads((stage / "receipt.json").read_bytes())["outputs_sha256"]["p3b/arms.json"]:
            raise ValueError("historical P3b receipt differs")
        arms = json.loads(data)["rows"]
        ops = tuple(sorted(arms[0]["operations"]))
        off = [r for r in arms if r["mode"] == "off" and r["host"] == "white-lion-node2"]
        results[stage.name] = dict(blocks=paired_blocks(arms, ops), input_sha256=pin(data),
                                   node2_boot_ids=sorted({r["boot_id"] for r in off}),
                                   node2_workload_digests=sorted({r["workload_sha256"] for r in off}),
                                   node2_program_tags=sorted({tag for r in off for tag in r["preexisting_program_tags"]}),
                                   node2_platform=off[0]["platform"],
                                   node2_off_steal=quartiles([r["steal"]["percent"] for r in off]),
                                   node2_off= {r["operation"]: r["run_median_ns"] for r in micro_summary(off)})
    output.write_bytes(canonical_bytes(results))


if __name__ == "__main__":
    action, left, right, out = sys.argv[1:]
    (timing if action == "isolation" else historical)(Path(left), Path(right), Path(out))
