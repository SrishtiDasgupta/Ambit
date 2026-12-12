"""Reproduce the two frozen Q5 projections and count their underlying records."""
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = next(parent for parent in HERE.parents if (parent / "src/ambit").is_dir())
sys.path.insert(0, str(ROOT))
from src.ambit.isc_campaign_v4_normalize import read_operations, source_view
from src.ambit.isc_scope_replay_source import read_transport

slot = "h-v4-lammps-01"
source = ROOT / "temp/isc-campaign-shell-f23r11797070769"
reader = HERE.parents[1] / "storage" / slot / "reader.json"
project = "/nfshome/ambit-projects/" + slot + "/project"


def category(op, path):
    if op == "connect":
        return "Socket connection"
    if path == project:
        return "Project directory"
    if path.startswith(project + "/"):
        return "Project files"
    if re.search(r"\.so(?:\.|$)", Path(path).name):
        return "Shared library"
    if path in {"/opt/site/lammps/bin/lmp", "/usr/bin/apptainer", "/usr/libexec/apptainer/bin/starter"}:
        return "Executable or launcher wrapper"
    if path.endswith(".sif"):
        return "Container image"
    if path.startswith(("/proc/", "/sys/", "/dev/", "mnt:[")):
        return "Pseudo-file or device"
    return "Other system or runtime path"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def locator(ref):
    return (Path(ref["file"]).name, ref["member"], ref["source_sha256"], ref["ordinal"])


report = json.loads(reader.read_bytes())
projections = {view: {} for view in ("AMBIT", "V4")}
for row in report["questions"]["rows"]:
    if row["question"] == "Q5" and row["view"] in projections and row["label"] == "resolved":
        units = projections[row["view"]]
        key = tuple(row["unit"])
        assert key not in units
        units[key] = locator(row["evidence"][0])

groups = defaultdict(list)
archive_hashes = {}
excluded = Counter()
for archive in sorted(source.glob("white-lion-node*-evidence.tar.gz")):
    with tarfile.open(archive) as tar:
        jobs = json.load(tar.extractfile("qualification.json"))["observed"]
    host = archive.name.split("-evidence")[0]
    archive_hashes[archive.name] = sha(archive)
    for job in jobs:
        replay = read_transport(archive, expected_host=host, expected_job=job,
                                expected_transport_sha256=archive_hashes[archive.name], directory="job-" + job)
        ops, _, _ = read_operations(replay, {}, source, {"files": {}, "shared_filesystem_roots": ["/nfshome"]})
        for row in ops:
            kind = row["operation"]
            if kind not in {"open", "connect"}:
                excluded["other operation: " + kind] += 1
                continue
            path = row.get("path" if kind == "open" else "address")
            if row["rank"] is None or not path:
                excluded["unranked " + kind if row["rank"] is None else "no key " + kind] += 1
                continue
            key = (job, row["rank"], path, "success" if row["success"] else row["errno"])
            groups[key].append(row)

assert groups.keys() == projections["AMBIT"].keys()
rows = []
tallies = defaultdict(Counter)
by_job = defaultdict(Counter)
late = 0
for key, events in sorted(groups.items(), key=lambda item: tuple(map(str, item[0]))):
    job, rank, path, outcome = key
    first = events[0]
    assert all(r["operation"] == first["operation"] for r in events)
    ref = locator(first["evidence"])
    assert ref == projections["AMBIT"][key]
    visible = [r for r in events if source_view(r, "V4", {})]
    v4 = key in projections["V4"]
    assert v4 == source_view(first, "V4", {})
    if v4:
        assert ref == projections["V4"][key]
    late += int(bool(visible) and not v4)
    cat = category(first["operation"], path)
    counts = dict(ambit_units=1, v4_units=int(v4), ambit_raw=len(events), v4_visible_raw=len(visible))
    rows.append([*key, first["operation"], cat, *counts.values(), *ref])
    for counter in (tallies[cat], by_job[job]):
        counter.update(counts)
        if outcome != "success":
            counter.update({"failed_" + k: v for k, v in counts.items()})

with (HERE / "units.csv").open("w", newline="") as out:
    writer = csv.writer(out)
    writer.writerow(["job", "rank", "path_or_address", "outcome", "operation", "category",
                     *counts, "archive", "member", "member_sha256", "first_ordinal"])
    writer.writerows(rows)
result = dict(reader_sha256=sha(reader), archive_sha256=archive_hashes, categories=tallies,
              jobs=by_job, total=sum(tallies.values(), Counter()), excluded_job_records=excluded,
              additional_units_with_later_v4_visible_record=late)
(HERE / "counts.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
