"""Reconcile gated job readiness with the independent task input opens."""
import hashlib
import json
from pathlib import Path
import tarfile

from src.ambit.study_history_noaa import file_records

here = Path(__file__).resolve().parent
repo = next(p for p in here.parents if (p / ".git").exists())
tag = "f23uid01"
host = "white-lion-node1"
root = repo / "temp" / ("isc-campaign-shell-" + tag)
archive = root / (host + "-evidence.tar.gz")
gate = json.loads((repo / "temp/isc-f23-prolog" / f"{tag}-gates-{host}.json").read_bytes())
results = []
with tarfile.open(archive) as transport:
    for receipt in gate["receipts"]:
        job = receipt["job"]
        target = "direct-first" if job == "16799" else "allocator-first"
        member = f"job-{job}/replay/filesystem/filesystem.raw"
        records = file_records({"filesystem/filesystem.raw": transport.extractfile(member).read()})
        matches = [dict(ordinal=i, pid=r.tgid, result=r.result, at=r.entry_boot_ns)
                   for i, r in records if any(path.rsplit(b"/", 1)[-1] == target.encode()
                   for path in (r.input_path, r.resolved_path))]
        results.append(dict(job=job, receipt=receipt, gate_seconds=(receipt["finished_ns"] -
                    receipt["started_ns"]) / 1e9, target=target, worker_opens=len(records),
                    matching_opens=matches))
print(json.dumps(dict(archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                      jobs=results), indent=2))
