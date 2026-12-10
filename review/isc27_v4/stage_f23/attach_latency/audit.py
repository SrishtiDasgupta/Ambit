"""Audit retained White Lion host-local admission and readiness markers."""
import csv
import gzip
import json
import math
import re
import tarfile
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[4]
REVIEW = ROOT / "review/isc27_v4"
TEMP = ROOT / "temp"
OUT = Path(__file__).resolve().parent


def read(path):
    with (gzip.open if path.suffix == ".gz" else open)(path, "rt") as source:
        return json.load(source)


def percentile(values, proportion):
    return sorted(values)[math.ceil(len(values) * proportion) - 1]


def stats(values):
    return (dict(n=len(values), median=median(values), p95=percentile(values, .95),
                 p99=percentile(values, .99), maximum=max(values)) if values else dict(n=0))


def phases(rows: list[dict]) -> dict:
    """Preserve measured boundaries without assigning time to uninstrumented calls."""
    e3 = next(r for r in rows if r["family"] == "E3a" and r["job"] == "15922"
              and r["host"] == "white-lion-node4")
    source = REVIEW / "stage_f21/e4_darshan/gr4j-s2b-1-r2/white-lion-node6.tar.gz"
    with tarfile.open(source) as archive:
        stem = next(m.name.removesuffix("/capture-binding.json") for m in archive.getmembers()
                    if m.name.endswith("-cache/replay/capture-binding.json"))

        def member(name: str) -> dict:
            return json.loads(archive.extractfile(f"{stem}/{name}").readline())

        binding = member("capture-binding.json")
        terminal = member("capture-terminal.json")
        assert binding["boot_id"] == terminal["boot_id"]
        start = terminal["binding_coverage"]["capture_started_boottime_ns"]
        ready = binding["collectors_ready_boottime_ns"]
        assert ready == terminal["binding_coverage"]["binding_ready_boottime_ns"]
        boundaries = [("capture-start", start)]
        for channel in ("process", "filesystem", "network-dns", "network-connect"):
            leaf = "events.jsonl" if channel == "process" else "context.jsonl"
            context = member(f"{channel}/{leaf}")["payload"]
            assert (context["boot_id"] == binding["boot_id"]
                    and context["node_name"] == binding["source_host"])
            boundaries.append((channel + "-startup-context", context["started_boot_ns"]))
        boundaries.append(("all-collectors-ready", ready))
    assert all(a[1] < b[1] for a, b in zip(boundaries, boundaries[1:]))
    return dict(
        typical_e3=dict(source=e3["source"], host=e3["host"], job=e3["job"],
                        boot_id=e3["boot_id"],
                        admission_to_capture_entry_s=(e3["capture_start"]-e3["admitted"])/1e9,
                        capture_entry_to_binding_s=e3["cold_s"],
                        binding_to_callback_s=(e3["callback"]-e3["ready"])/1e9),
        e4_archive=dict(source=str(source.relative_to(ROOT)), member_root=stem,
                        sha256=sha256(source.read_bytes()).hexdigest(),
                        host=binding["source_host"], boot_id=binding["boot_id"],
                        job=binding["capture_cgroup"].rsplit("_", 1)[1],
                        boundaries_boottime_ns=dict(boundaries),
                        spans_s=[dict(start=a[0], end=b[0], seconds=(b[1]-a[1])/1e9)
                                 for a, b in zip(boundaries, boundaries[1:])]),
    )


def main():
    rows = {}
    unnamed = []
    skipped = Counter()

    def add(data, family, source, host=None, capture=None):
        host = host or data.get("host")
        if host == "white-lion-login":
            return
        if data.get("mode") == "off":
            return
        scopes = data.get("scopes", data.get("captures"))
        if isinstance(scopes, dict):
            for role, child in scopes.items():
                add(child, family, source, host, role)
            if data.get("missing_scope"):
                unnamed.append(dict(family=family, host=host, source=source,
                                    reason=data["missing_scope"] + " scope unready"))
            return
        terminal = data.get("terminal") or {}
        boot = terminal.get("boot_id") or data.get("boot_id")
        if not host or not re.fullmatch(r"white-lion-node[0-9]+", host):
            return
        coverage = terminal.get("binding_coverage") or {}
        job = data.get("job") or (data.get("scheduler_parent") or {}).get("job")
        if not job:
            match = re.search(r"/job_(\d+)$", terminal.get("capture_cgroup", ""))
            job = match[1] if match else None
        if not job or not boot:
            if not any(x["source"] == source and x.get("host") == host for x in unnamed):
                unnamed.append(dict(family=family, host=host, source=source,
                                    reason="job or worker boot unavailable"))
            return
        job = str(job)
        if terminal.get("boot_id", boot) != data.get("boot_id", boot) or terminal.get("source_host", host) != host:
            raise ValueError(f"{source}: capture identity differs")
        target = terminal.get("capture_cgroup", "")
        if target and not target.endswith("/job_" + job):
            raise ValueError(f"{source}: capture job differs")
        start = coverage.get("capture_started_boottime_ns")
        ready = coverage.get("binding_ready_boottime_ns")
        seen = data.get("cgroup_first_seen_boottime_ns")
        admission = data.get("admission_verified_boottime_ns")
        callback = data.get("collectors_ready_boottime_ns")
        if admission and ready and not (seen <= admission <= start <= ready <= callback):
            raise ValueError(f"{source}: E3 clock order differs")
        if start and ready and start > ready:
            raise ValueError(f"{source}: capture clock order differs")
        row = dict(family=family, host=host, job=job, boot_id=boot, role=capture, source=source,
                   ready=ready, capture_start=start, worker_first_seen=seen, admitted=admission,
                   callback=callback, capture_errors=terminal.get("errors", []),
                   capture_lifecycle_complete=terminal.get("capture_lifecycle_complete"),
                   cold_s=(ready-start)/1e9 if start and ready else None,
                   admission_s=(ready-admission)/1e9 if admission and ready else None,
                   admission_callback_s=(callback-admission)/1e9 if admission and callback else None,
                   first_seen_callback_s=(callback-seen)/1e9 if seen and callback and admission else None)
        key = (host, boot, job)
        if key in rows:
            prior = rows[key]
            if prior["ready"] and ready and prior["ready"] != ready:
                raise ValueError(f"{source}: same execution has conflicting readiness")
            if (bool(prior["admitted"]), bool(prior["ready"])) >= (bool(admission), bool(ready)):
                return
        rows[key] = row

    def files(paths, family, scenario=False, inherited_mode=None):
        for path in sorted(set(paths)):
            source = str(path.relative_to(ROOT))
            if scenario:
                match = re.search(r"-((s[1-4]|s2b|s3[bc]))-\d\d-", path.name)
                if not match:
                    continue
                group = match[1].upper()
            else:
                group = family
            try:
                data = read(path)
                if "stdout" in data:
                    if data.get("rc") != 0:
                        if inherited_mode != "off":
                            unnamed.append(dict(family=group, host=re.search(r"white-lion-node\d+", path.name)[0],
                                                source=source, reason="worker operator failed",
                                                detail=(data.get("stderr") or data["stdout"])[-500:]))
                        continue
                    data = json.loads(data["stdout"])
            except (ValueError, KeyError) as error:
                unnamed.append(dict(family=group, source=source, reason=str(error)))
                continue
            if "hosts" in data and "mode" in data:
                if data["mode"] == "off":
                    skipped[group] += 1
                    continue
                for host, result in data["hosts"].items():
                    add(result, group, source+"#hosts/"+host, host)
                for missing in sorted(set(data.get("e3_nodes") or ()) - set(data["hosts"])):
                    unnamed.append(dict(family=group, host=missing, source=source,
                                        reason="allocated worker receipt missing"))
            else:
                match = re.search(r"white-lion-node\d+", path.name)
                add(data, group, source, match[0] if match else None)

    e2b = REVIEW / "stage_g/e2b"
    files([p for folder in ("runs", "pilots", "pilot_attempts", "diagnostics")
           for p in e2b.glob(folder+"/*.json.gz")], "E2b")
    for run in sorted((TEMP / "isc-e2b-208/arms").glob("*")):
        if "t6" in run.name:
            continue
        intent = run / "intent.json"
        mode = read(intent).get("mode") if intent.exists() else None
        files(run.glob("white-lion-node*.json"), "E2b", inherited_mode=mode)
    files(e2b.glob("qualification/isc-transit-*-white-lion-node*.json.gz"), "E2b preflight")
    for group, directory, prefix in (("E3a", "e3a_scaling", "e3a"), ("E3b", "e3b_open_rate", "e3b")):
        stage = REVIEW / "stage_h/e3" / directory
        files(list(stage.glob("runs/*.json.gz")) + list(stage.glob("pilots/*.json.gz")), group)
        for run in sorted((TEMP / "isc-e3/arms").glob(f"*-{prefix}-*")):
            intent = run / "intent.json"
            mode = read(intent).get("mode") if intent.exists() else None
            files(run.glob("white-lion-node*.json"), group, inherited_mode=mode)
    e3 = REVIEW / "stage_h/e3"
    files(list(e3.glob("qualification/evidence/*node*.json.gz")) +
          list(e3.glob("failed-canary-*/original/evidence/*node*.json.gz")), "E3 canary")
    files(e3.glob("e3b_qualification_*/**/pilot-*.json.gz"), "E3b")
    files(e3.glob("e3c_submission_storm/**/*white-lion-node*.json.gz"), "E3c parent")
    scenario = TEMP / "isc-scope/contain"
    files(list(scenario.glob("*result-white-lion-node*.json")) +
          list(e2b.glob("qualification/s1-*-result-white-lion-node*.json.gz")), "scenario", scenario=True)
    for path in sorted(scenario.glob("*-replay-white-lion-node*.tar.gz")):
        match = re.search(r"-((s[1-4]|s2b|s3[bc]))-\d\d-", path.name)
        if not match:
            continue
        group = match[1].upper()
        rel = str(path.relative_to(ROOT))
        with tarfile.open(path) as archive:
            for entry in archive:
                if entry.isfile() and entry.name.endswith("/replay/capture-terminal.json"):
                    terminal = json.load(archive.extractfile(entry))
                    add({"terminal": terminal}, group, rel+"#"+entry.name, terminal.get("source_host"))
    files((REVIEW / "stage_f21/e4_darshan").glob("*/*white-lion-node*.json.gz"), "E4")
    files((TEMP / "isc-e4/coobs").glob("**/*white-lion-node*.json"), "E4 pilot")
    inventory = sorted(rows.values(), key=lambda row: (row["family"], int(row["job"]), row["host"]))
    groups = defaultdict(list)
    for row in inventory:
        for family in (row["family"], "ALL"):
            groups[family, row["host"]].append(row)
            groups[family, "all workers"].append(row)
    summaries = []
    for (family, host), items in sorted(groups.items()):
        summary = dict(family=family, host=host, worker_jobs=len(items), no_ready=sum(r["ready"] is None for r in items))
        for metric in ("cold_s", "admission_s", "admission_callback_s", "first_seen_callback_s"):
            summary[metric] = stats([r[metric] for r in items if r[metric] is not None])
        summaries.append(summary)
    allocations = defaultdict(list)
    for row in inventory:
        if row["first_seen_callback_s"] is not None:
            allocations[row["family"], row["job"]].append(row["first_seen_callback_s"])
    receipt = dict(samples=inventory, incomplete_receipts=unnamed, off_aggregate_receipts=dict(skipped),
                   phase_evidence=phases(inventory),
                   summaries=summaries, allocation_maxima=[dict(family=family, job=job, n=len(values),
                   max_first_seen_callback_s=max(values)) for (family, job), values in sorted(allocations.items())])
    (OUT / "results.json.gz").write_bytes(gzip.compress(
        (json.dumps(receipt, sort_keys=True, indent=2)+"\n").encode(), mtime=0))
    with (OUT / "distributions.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(("cohort", "host", "worker_jobs", "no_ready", "metric", "n", "median_s",
                         "p95_s", "p99_s", "max_s"))
        for row in summaries:
            for metric in ("cold_s", "admission_s", "admission_callback_s", "first_seen_callback_s"):
                d = row[metric]
                writer.writerow([row["family"], row["host"], row["worker_jobs"], row["no_ready"], metric, d["n"],
                                 *(round(d[key], 6) if key in d else "" for key in ("median", "p95", "p99", "maximum"))])


if __name__ == "__main__":
    main()
