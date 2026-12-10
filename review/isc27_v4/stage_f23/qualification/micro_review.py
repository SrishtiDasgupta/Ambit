"""Read the P3b archive and retain complete paired overhead blocks."""
import argparse
import json
from pathlib import Path
from statistics import median

from src.ambit.isc_perf_p3b_report import micro_summary, read_block


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("staged", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = read_block(args.archive, json.loads(args.staged.read_bytes()))
    by_index = {r["index"]: r for r in rows}
    pairs = []
    for offset in range(0, 24, 4):
        block = [by_index.get(i) for i in range(offset, offset+4)]
        if any(r is None or not r["qualified"] for r in block):
            pairs.append(dict(block=offset//4+1, eligible=False, reasons=[None if r is None else
                              dict(arm=r["index"], error=r["error"], capture_errors=r["capture_errors"],
                                   missing_terminals=r["missing_terminals"], qualified=r["qualified"])
                              for r in block]))
            continue
        operations = sorted(block[0]["operations"])
        deltas = {}
        for op in operations:
            values = [r["operations"][op]["median_ns"] for r in block]
            a, b, c, d = values
            deltas[op] = dict(raw_ns=values, paired_delta_ns=[b-a, c-d],
                              block_delta_ns=((b-a)+(c-d))/2)
        pairs.append(dict(block=offset//4+1, profile=block[1]["mode"], eligible=True, operations=deltas))
    summary = {}
    for mode in ("default", "full"):
        qualified = [r for r in pairs if r.get("eligible") and r["profile"] == mode]
        summary[mode] = dict(n=len(qualified), median_block_delta_ns={
            op: median(r["operations"][op]["block_delta_ns"] for r in qualified)
            for op in qualified[0]["operations"]} if qualified else {})
    args.output.write_text(json.dumps(dict(arms=rows, blocks=pairs, median_complete_blocks=summary,
                                           descriptive_summary=micro_summary(rows)),
                                      sort_keys=True, indent=2)+"\n")


if __name__ == "__main__":
    main()
