"""Reproduce the existing shared-node1 128 MiB rate-grid comparison."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tarfile

from .isc_d3c_campaign import DEST
from .isc_d3_offline import digest, write
from .isc_perf_p3b_report import rate_summary, read_block

WORK=Path("temp/isc-e-writer")
ARCHIVE=WORK/"rate-shared-p101"/"white-lion-node1.tar.gz"
REPORT=DEST/"open_rate"


def prepare():
    names=("isc_perf_p3b_live.py","isc_perf_p3b.py","isc_perf_probe.py","isc_perf_delivery_sweep.py",
           "isc_perf_bpf.c","isc_perf_open_rate.c","isc_perf_workload.c","isc_poll100.py","isc_poll100.c")
    with tarfile.open(WORK/"tools-p101.tar.gz","x:gz") as archive:
        for name in names:
            raw=Path(__file__).with_name(name).read_bytes()
            entry=tarfile.TarInfo(name)
            entry.size=len(raw)
            entry.mode=0o444
            archive.addfile(entry,io.BytesIO(raw))


def report():
    staged=json.loads((WORK/"staged/white-lion-node1.json").read_bytes())
    rows=read_block(ARCHIVE,staged)
    if [r["index"] for r in rows]!=list(range(12,24)):
        raise ValueError("the 12 assigned rate arms did not close")
    with tarfile.open(ARCHIVE) as src:
        for row in rows:
            name=f'results/{row["index"]:02}-{row["mode"]}/arm.json'
            arm=json.load(src.extractfile(name))
            row["poll100"]=arm.get("poll100")
            if row["qualified"] and (not row["poll100"] or set(row["poll100"]["nominal_milliseconds"].values())!={100}):
                raise ValueError("qualified rate arm did not verify cadence")
    summary=rate_summary(rows)
    REPORT.mkdir(exist_ok=True)
    evidence=REPORT/"white-lion-node1.tar.gz"
    evidence.write_bytes(ARCHIVE.read_bytes())
    write(REPORT/"results.json",dict(arms=rows,rates=summary,raw_sha256=digest(evidence.read_bytes())))
    lines=["# Node1 open-rate loss check at 100 ms","",
           "Shared CPU placement, native collector nice −5 and the 128 MiB filesystem ring. Rates "
           "report the slowest of the three intervals in each qualifying arm.","",
           "| Profile | Highest tested zero-loss opens/s |",
           "|---|---:|"]
    for row in summary:
        point=row["highest_tested_lossless"]
        value=f'{point["achieved_opens_s"]:,.0f}' if point else "unavailable"
        lines.append(f'| {row["profile"].upper()} | {value} |')
    lines+=["","The per-arm results retain offered and achieved rates, losses, storage and archive closure."]
    (REPORT/"summary.md").write_text("\n".join(lines)+"\n")
    write(REPORT/"receipt.json",dict(files={p.name:digest(p.read_bytes()) for p in REPORT.iterdir()
                                          if p.is_file() and p.name!="receipt.json"}))


if __name__=="__main__":
    {"prepare":prepare,"report":report}[sys.argv[1]]()
