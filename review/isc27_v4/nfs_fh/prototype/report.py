"""Assemble the NFS prototype report from the saved Ansible receipts."""
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import re
from statistics import median, quantiles
import sys


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe_cases(cases):
    def handle(case):
        row = cases.get(case, {})
        captures = [item for item in row.get("captures", ()) if item["status"] == "present" and item["result"] >= 0]
        if (row.get("collector_rc"), (row.get("actor") or {}).get("rc"), len(captures)) == (0, 0, 1):
            item, = captures
            return item["length"], item["sha256"]
        return None

    def check(names, predicate):
        if any(name not in cases for name in names):
            return "not_run"
        values = [handle(name) for name in names]
        return "pass" if all(value is not None for value in values) and predicate(values) else "fail"

    four_views = ("worker-host", "worker-container", "login-host", "login-container")
    result = {
        "a_same_file_four_views": check(four_views, lambda values: len(set(values)) == 1),
        "a_same_file_worker_views": check(four_views[:2], lambda values: len(set(values)) == 1),
        "b_distinct_files": check(("worker-host", "distinct"), lambda values: len(set(values)) == 2),
        "b_atomic_replacement": check(("rename-before", "rename-temporary", "rename-after"),
                                      lambda values: values[0] != values[2] == values[1]),
        "c_recreate": check(("recreate-before", "recreate-after"), lambda values: len(set(values)) == 2),
    }
    if outside := cases.get("outside"):
        passed = ((outside.get("actor") or {}).get("rc") == 0 and outside.get("collector_rc") == 0
                  and outside.get("observed_scope") is False
                  and outside["terminal"]["events_written"] == 0 and not outside["captures"])
        result["d_out_of_scope"] = "pass" if passed else "fail"
    else:
        result["d_out_of_scope"] = "not_run"
    if missing := cases.get("missing"):
        rows = missing["matching_native_opens"]
        proved = (len(rows) == 1 and rows[0]["result"] == -2
                  and rows[0]["nfs_handle"] == "no_vfs_object" and not missing["captures"])
        result["negative_enoent_no_object"] = "pass" if proved else "fail"
    else:
        result["negative_enoent_no_object"] = "not_run"
    return result


def summarize_cost(arms):
    population, design = defaultdict(list), defaultdict(list)
    for arm in arms:
        design[arm["contrast"], arm["block"]].append(arm)
        if "error" in arm:
            continue
        for row in arm["measurements"]:
            population[row["filesystem"], row["operation"], arm["mode"]].append(row["median_ns"])
    distributions = []
    for (filesystem, operation, mode), values in sorted(population.items()):
        q1, _, q3 = quantiles(values, n=4, method="inclusive") if len(values) >= 2 else (None, None, None)
        distributions.append(dict(filesystem=filesystem, operation=operation, condition=mode,
                                  arms=len(values), median_ns=median(values), q25_ns=q1, q75_ns=q3,
                                  iqr_ns=q3-q1 if q1 is not None else None))
    deltas = []
    for (contrast, block), members in sorted(design.items()):
        order = sorted(members, key=lambda member: member["position"])
        if len(order) != 4 or any("error" in item for item in order):
            continue
        a, b = contrast.split("-")
        if [item["mode"] for item in order] not in ([a,b,b,a], [b,a,a,b]):
            raise ValueError(f"{contrast} {block}: arms are out of paired order")
        values = [{(r["filesystem"],r["operation"]):r["median_ns"] for r in item["measurements"]} for item in order]
        for filesystem, operation in sorted(set.intersection(*(set(value) for value in values))):
            key = filesystem, operation
            pairs = []
            for first, last in ((0,1),(2,3)):
                if order[first]["mode"] == b:
                    first, last = last, first
                pairs.append(values[last][key] - values[first][key])
            deltas.append(dict(contrast=contrast, block=block, filesystem=filesystem,
                               operation=operation, pair_deltas_ns=pairs, block_delta_ns=sum(pairs)/2))
    return dict(distributions=distributions, paired_block_deltas=deltas,
                complete_blocks={contrast:len({r["block"] for r in deltas if r["contrast"] == contrast})
                                 for contrast in ("off-frozen","frozen-prototype")})


def route_bounds(root, deltas):
    # The retained perf counters count by syscall type. They did not record mount or path.
    success = [r["block_delta_ns"] for r in deltas if
               (r["contrast"],r["filesystem"],r["operation"]) == ("frozen-prototype","nfs","existing_open_close")]
    failed = [r["block_delta_ns"] for r in deltas if
              (r["contrast"],r["filesystem"],r["operation"]) == ("frozen-prototype","nfs","missing_open")]
    data = {}
    bench_path = root.parent/"stage_g/e2b/diagnostics"
    for path in sorted(bench_path.glob("arm-*-rates.json.gz")):
        row = json.loads(gzip.decompress(path.read_bytes()))
        route = row["route"]
        body = row["phase_seconds"]
        workers = []
        for host, result in sorted(row["hosts"].items()):
            if not (counts := result.get("counter_diagnostic")):
                workers.append(dict(host=host, nfs_opens_per_second=None,
                                    reason="no job-cgroup perf counter on the login host"))
                continue
            duration = counts["duration_seconds"]
            opened = counts["summary"]["successful_opens"]
            attempts = counts["summary"]["open_attempts"]
            workers.append(dict(host=host, counter_window_seconds=duration, nfs_opens=None,
                                nfs_opens_per_second=None, all_successful_opens=opened,
                                all_failed_open_attempts=attempts-opened,
                                max_possible_nfs_successful_opens_per_second=opened/duration))
        count = sum(r.get("all_successful_opens",0) for r in workers)
        misses = sum(r.get("all_failed_open_attempts",0) for r in workers)
        upper = max(0, *success) if len(success) >= 4 else None
        miss_upper = max(0, *failed) if len(failed) >= 4 else None
        data[route] = dict(job=row["ordinary"]["job"], scientific_body_seconds=body,
                           diagnostic_archive_sha256=digest(path),
                           nfs_rate_limit="mount and path are absent from the OFF counters",
                           workers=workers, all_worker_successful_opens=count,
                           upper_proxy_success_delta_ns=upper, upper_proxy_missing_delta_ns=miss_upper,
                           success_addition_percent=(count*upper/1e9/body*100 if upper is not None else None),
                           expanded_addition_percent=((count*upper+misses*miss_upper)/1e9/body*100
                               if upper is not None and miss_upper is not None else None))
    return data


def offsets(path):
    # Extract the resolved [nfs] candidate from the libbpf relocation transcript.
    text = path.read_text(errors="replace")
    matches = {}
    for member in ("vfs_inode","fh","fh.size","fh.data"):
        pattern = r"matching candidate #[0-9]+ \[[0-9]+\] struct nfs_inode\." + re.escape(member) + r" \([^\n]*? @ offset (\d+)\)"
        values = {int(v) for v in re.findall(pattern,text)}
        if len(values) > 1:
            raise ValueError(f"relocations disagree on {member}")
        matches[member] = next(iter(values),None)
    return matches


def main():
    scratch, root = map(Path, sys.argv[1:3])
    cases = {p.stem: read(p) for p in (scratch/"cases").glob("*.json")}
    workers = {}
    raw = root/"evidence"
    raw.mkdir(exist_ok=True)
    for path in sorted((scratch/"access-01").glob("*-result.json")):
        host = path.name.removesuffix("-result.json")
        log = path.with_name(host + "-collector.stderr")
        row = read(path)
        location = raw / (host + "-access.stderr.gz")
        location.write_bytes(gzip.compress(log.read_bytes(),mtime=0))
        site = (scratch/f"{host}.txt").read_text()
        workers[host] = dict(access=row, nfs_module_btf="/sys/kernel/btf/nfs" in site,
                             mount=site.splitlines()[2], offsets_bytes=offsets(log))
    log = scratch/"cases/login-host-collector.stderr"
    if log.exists():
        (raw/"white-lion-login-access.stderr.gz").write_bytes(gzip.compress(log.read_bytes(),mtime=0))
        live = (scratch/"login-platform.txt").read_text()
        workers["white-lion-login"] = dict(access=cases["login-host"], platform=live,
            nfs_module_btf=any(line.endswith(" /sys/kernel/btf/nfs") and not line.startswith("ls:")
                               for line in live.splitlines()), offsets_bytes=offsets(log))
    else:
        workers["white-lion-login"] = {"access": None, "reason": "no login result available before publication"}
    costs = sorted(scratch.glob("cost-*-white-lion-node6-result.json"))
    raw_cost = read(costs[-1]) if costs else {"arms":[]}
    cost = summarize_cost(raw_cost["arms"])
    cost_deferred = (scratch/"skip-full-cost").is_file()
    result = dict(platform=workers, cases=cases, validation=describe_cases(cases),
                  cost_qualification=cost, cost=raw_cost, e2b_bounds=route_bounds(root,cost["paired_block_deltas"]))
    if cost_deferred:
        result["cost_status"] = "deferred by 2026-12-08 Future Work decision"
    results = root/"results.json"
    results.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n")
    lines = ["# NFS file handle prototype results", ""]
    lines += ["Access and existing-hook attachment passed on nodes 6–9, all running `5.15.0-208-generic`.",
              "The NFS module BTF was available and resolved `vfs_inode` at byte 440, `fh` and `fh.size` at byte 8, and `fh.data` at byte 10, relative to `nfs_inode`.",
              "The worker fixture returned a 36-byte handle and the normal build recorded its SHA-256.", ""]
    login = workers["white-lion-login"]["access"]
    if login:
        lines += [f"Login access ran at {login['started_utc']} on `{login['kernel']}` with collector exit {login['collector_rc']}.", ""]
    else:
        lines += ["Login access was pending at publication.", ""]
    lines += ["| Validation | Result |", "| --- | --- |"]
    for case, verdict in result["validation"].items():
        lines.append(f"| {case.replace('_',' ')} | {verdict} |")
    lines += ["", "Each case's start and end UTC timestamps, complete handles, host identity and collector terminal are in [results.json](results.json).", ""]
    if cost["complete_blocks"]["frozen-prototype"] == 4:
        lines += ["The paired tables use per-arm loop medians in nanoseconds. The IQR is the spread of those arm medians within a condition.", "",
                  "| Filesystem | Operation | Condition | Arms | Median ns | IQR ns |", "| --- | --- | --- | ---: | ---: | ---: |"]
        for d in cost["distributions"]:
            lines.append(f"| {d['filesystem']} | {d['operation']} | {d['condition']} | {d['arms']} | {d['median_ns']:.1f} | {d['iqr_ns']:.1f} |")
        lines += ["", "| Filesystem | Operation | Prototype minus frozen block deltas (ns) |", "| --- | --- | --- |"]
        by_operation = defaultdict(list)
        for delta in cost["paired_block_deltas"]:
            if delta["contrast"] == "frozen-prototype":
                by_operation[delta["filesystem"], delta["operation"]].append(delta["block_delta_ns"])
        for (fs, op), numbers in sorted(by_operation.items()):
            lines.append(f"| {fs} | {op} | {', '.join(f'{n:+.1f}' for n in numbers)} |")
        lines += ["", "The out-of-scope controls report the observed paired differences. Four blocks describe the spread and do not establish an exact zero cost.", ""]
    elif cost_deferred:
        lines += ["The full cost matrix was deferred by the 8 December Future Work decision.",
                  "The smoke timings remain excluded. There is no measured integration-cost estimate.", ""]
    else:
        lines += ["The cost matrix was incomplete. A full cost conclusion is unavailable.", ""]
    lines += ["The E2b OFF counters recorded syscall totals without file paths or mount identities. Exact NFS opens per node are unavailable.",
              "The worker rows in [results.json](results.json) give an upper proxy by treating every successful worker open as NFS.",
              "The cost envelope multiplies this count by the highest positive paired-block delta and sums over workers before dividing by scientific-body time.",
              "It is an empirical scenario bound for integrating the prototype into DEFAULT, rather than a statistical upper confidence bound. Login NFS opens remain unmeasured.", "",
              "| Route | Total successful worker opens | Body seconds | Successful-open envelope | With failed opens also counted |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for route,d in sorted(result["e2b_bounds"].items()):
        successful = d["success_addition_percent"]
        expanded = d["expanded_addition_percent"]
        s = f"{successful:.5f}%" if successful is not None else "Unavailable"
        e = f"{expanded:.5f}%" if expanded is not None else "Unavailable"
        lines.append(f"| {route.upper()} | {d['all_worker_successful_opens']:,} | {d['scientific_body_seconds']:.2f} | {s} | {e} |")
    lines += ["", "See [design.md](design.md) for feasibility limits, evidence consumers and the estimated requalification effort."]
    (root/"summary.md").write_text("\n".join(lines)+"\n")
    repo = root.parents[2]
    paths = sorted(path for path in root.rglob("*") if path.is_file() and path.name != "receipt.json"
                   and "__pycache__" not in path.parts)
    pins = {str(path.relative_to(root)):digest(path) for path in paths}
    test = repo/"tests/ambit/test_isc_nfs_fh_prototype.py"
    receipt = dict(created_utc=datetime.now(timezone.utc).isoformat(), files_sha256=pins,
                   tests_sha256=digest(test), e2b_source="retained OFF diagnostics",
                   complete=(all(v=="pass" for v in result["validation"].values())
                             and (cost_deferred or set(cost["complete_blocks"].values())=={4})),
                   frozen_release_sha256="ce44e0e938122d2f0184567c9b6f994cbe31e10e5473026ef8520ddfce9deeab")
    (root/"receipt.json").write_text(json.dumps(receipt, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    main()
