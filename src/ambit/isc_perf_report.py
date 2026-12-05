"""Recompute performance comparisons from immutable micro and macro arm files."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import statistics

from .isc_perf_macro import arms
from .isc_perf_micro_schedule import accepted
from .isc_perf_probe import HOSTS, MODES, SELECTION


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def collector_delta(a: dict, b: dict, hz: int, elapsed_ns: int) -> dict:
    if (a["pid"], a["start_ticks"]) != (b["pid"], b["start_ticks"]) or hz <= 0 or elapsed_ns <= 0:
        raise ValueError("invalid collector identity or sampling interval")
    def thread_delta(key):
        if set(a["tasks"]) != set(b["tasks"]) or not a["tasks"]:
            return None
        differences = []
        for tid, before in a["tasks"].items():
            low, high = before[key], b["tasks"][tid][key]
            if low is None or high is None or high < low:
                return None
            differences.append(high-low)
        return sum(differences)
    wakes = thread_delta("se.statistics.nr_wakeups")
    return dict(cpu_seconds=(b["cpu_ticks"]-a["cpu_ticks"])/hz, peak_rss_kib=b["peak_rss_kib"],
                wakeups_per_second=None if wakes is None else wakes*1e9/elapsed_ns,
                context_switches=thread_delta("nr_switches"),
                io_delta={k: b["io"][k]-v for k, v in a["io"].items()})


def paired(rows: list[dict]) -> dict:
    index = {x["mode"]: x for x in rows}
    if set(index) != {"ON", "OFF"} or len(rows) != 2:
        raise ValueError("pair requires exactly both modes")
    on, off = index["ON"], index["OFF"]
    valid = all(row["verified"] and type(row["elapsed_ns"]) is int and row["elapsed_ns"] > 0 for row in rows)
    if valid and (not on["job"] or not off["job"] or on["job"] == off["job"]):
        raise ValueError("distinct verified jobs required")
    difference = on["elapsed_ns"]-off["elapsed_ns"] if valid else None
    return dict(order=[x["mode"] for x in rows], arms=[x["id"] for x in rows], valid=valid,
                on_ns=on["elapsed_ns"], off_ns=off["elapsed_ns"], difference_ns=difference,
                slowdown_percent=100*difference/off["elapsed_ns"] if valid else None,
                failures=[x["reason"] for x in rows if not x["verified"]])


def rank_duration(job: str, begin: dict, end: dict) -> int:
    a, b = begin["process_begin"], end["process_end"]
    if (begin["job_id"] != job or any(begin[k] != end[k] for k in ("job_id", "step_id", "host", "rank"))
            or a["host"] != begin["host"] or any(a[k] != b[k] for k in ("host", "boot_id", "pid", "start_ticks"))
            or b["observed_boottime_ns"] < a["observed_boottime_ns"]):
        raise ValueError("rank phase markers have different process identities or clock order")
    return b["observed_boottime_ns"] - a["observed_boottime_ns"]


def phases(root: Path, arm: dict) -> dict:
    if arm["workload"] == "noaa":
        ordinary = load(root / "ordinary/ordinary.json")
        begin, end = [sorted(ordinary[k], key=lambda r: r["rank"]) for k in ("science_begins", "science_ends")]
        if [r["rank"] for r in begin] != list(range(8)):
            raise ValueError("incomplete NOAA rank phase inventory")
        durations = [rank_duration(arm["job"], a, b) for a, b in zip(begin, end, strict=True)]
        return dict(rank_science_ns=durations, longest_rank_science_ns=max(durations),
                    login_preparation_ns=ordinary["prep_end_ns"]-ordinary["prep_start_ns"],
                    login_submit_command_ns=ordinary["submission_end_ns"]-ordinary["submission_start_ns"])
    outputs = list((root / "ordinary").rglob("slurm.stdout"))
    if len(outputs) != 1:
        raise ValueError("LAMMPS output missing or duplicated")
    loops = re.findall(r"^Loop time of ([0-9.eE+-]+) on 8 procs for (\d+) steps with 256 atoms$",
                       outputs[0].read_text(), re.MULTILINE)
    if [steps for _, steps in loops] != ["1", "11"]:
        raise ValueError("fixed T001 loop timing unavailable")
    seconds = [float(t) for t, _ in loops]
    return dict(integration_loop_seconds=seconds, total_integration_loop_seconds=sum(seconds))


def historical_phases(temp: Path, historic: Path) -> tuple[dict, list[Path]]:
    path = historic / "overhead/results.json"
    receipt = load(historic / "overhead/receipt.json")
    if hashlib.sha256(path.read_bytes()).hexdigest() != receipt["output_sha256"][path.name]:
        raise ValueError("published Stage D overhead result differs from its receipt")
    selected = {}
    files = [path, historic / "overhead/receipt.json"]
    for arm in load(path)["arms"]:
        route = "noaa" if "noaa" in arm["id"] else "lammps"
        root = temp / arm["id"]
        sources = list((root / "ordinary").rglob("ordinary.json" if route == "noaa" else "slurm.stdout"))
        for source in sources:
            if hashlib.sha256(source.read_bytes()).hexdigest() != arm["files_sha256"][str(source)]:
                raise ValueError("Stage D phase input differs from its timed arm")
        files.extend(sources)
        selected[arm["id"]] = dict(job=arm["job"], mode=arm["mode"], pair=arm["pair"],
                                   step_ns=arm["elapsed_ns"], **phases(root, dict(arm, workload=route)))
    return selected, files


def counters(inventory: dict) -> dict:
    network = ("entries_observed exits_observed ring_events_submitted ring_reservation_failures "
               "pending_misses pending_update_failures detail_capture_failures entry_capture_failures "
               "join_misses peer_resolution_misses detail_missing_socket detail_missing_cookie "
               "detail_missing_namespace detail_unsupported_family detail_unsupported_socket_type "
               "detail_map_update_failures peer_connected_state_misses peer_user_read_failures "
               "peer_endpoint_parse_failures")
    lifecycle = "kernel_events_observed ring_events_submitted ring_reservation_failures"
    layouts = {
        "network-connect": network, "network-transfer": network, "process": lifecycle,
        "success": lifecycle + " identity_read_failures stdout_submitted stdout_dropped",
        "filesystem": ("syscall_entries_observed objects_enriched syscall_exits_observed "
                       "kernel_operations_observed ring_events_submitted ring_reservation_failures "
                       "pending_misses pending_update_failures unadmitted_exits"),
        "network-dns": ("sender_calls_observed sender_witnesses_created sender_calls_failed "
                        "sender_witness_misses sender_witness_conflicts sender_payload_mismatches "
                        "unsupported_topology identity_read_failures queries_observed responses_observed "
                        "ring_events_submitted ring_reservation_failures pending_misses pending_update_failures"),
    }
    results = {}
    for role, val in inventory.items():
        maps = {}
        for item in val["maps"]:
            if "counters" not in item:
                continue
            fields = layouts[role].split()
            if role in ("network-transfer", "network-connect") and item["bytes_value"] == 8:
                fields = ["occurrences"]
            if item["bytes_value"] != 8 * len(fields):
                raise ValueError(f"{role} counter layout differs")
            maps[str(item["id"])] = dict(name=item["name"], counters={
                key: dict(zip(fields, values, strict=True)) for key, values in item["counters"].items()})
        results[role] = maps
    return results


def check_programs(inventory: dict, off_programs: list[dict]) -> dict:
    off = {p["tag"] for p in off_programs}
    result = {}
    for role, owned in inventory.items():
        programs = owned["programs"]
        attached = {link["prog_id"] for link in owned["links"]}
        for descriptor in owned.get("tracepoint_fds", []):
            if (role != "success" or descriptor["fd_type"] != "tracepoint" or descriptor["event"] != "sys_exit_write"
                    or not any(p["id"] == descriptor["prog_id"] and p["type"] == 5 for p in programs)):
                raise ValueError(f"{role} unexpected perf attachment")
            attached.add(descriptor["prog_id"])
        if not programs or {p["id"] for p in programs} != attached:
            raise ValueError(f"{role} attached program inventory differs")
        tags = sorted(p["tag"] for p in programs)
        if off.intersection(tags):
            raise ValueError(f"OFF inventory contains a {role} sensor program")
        result[role] = tags
    return result


def micro(temp: Path, *, series: str = "p0") -> tuple[dict, list[Path]]:
    from .isc_perf_micro_schedule import fixed_cells
    expected_modes = {mode for _, mode in fixed_cells(series)}
    reports = {}
    files = []
    for host in HOSTS:
        sessions = {}
        off_paths = list(temp.glob(f"isc-{series}-*/" + host + "/bpf-off.json"))
        off_paths = [p for p in off_paths if accepted(p.parent.parent, host, "off")]
        if len(off_paths) != 1:
            raise ValueError(f"{host} needs a single completed OFF program inventory")
        off_programs = load(off_paths[0])
        for folder in sorted(temp.glob(f"isc-{series}-*/" + host)):
            if not (folder / "report.json").is_file():
                continue
            info = load(folder / "report.json")
            mode = info["mode"]
            if not accepted(folder.parent, host, mode):
                continue
            if mode in sessions:
                raise ValueError(f"duplicate completed micro block {host}/{mode}")
            files.extend(p for p in sorted(folder.rglob("*")) if p.is_file())
            data = {}
            ops = {}
            fingerprints = None
            for name in MODES:
                row = load(folder / (name + ".json"))
                elapsed = row["end_ns"] - row["start_ns"]
                if row["rc"] != 0 or elapsed <= 0:
                    raise ValueError("unsuccessful benchmark")
                for r in row["operations"]:
                    if r["iterations"] != 100000 or r["warmup"] != 1000 or not (
                            0 <= r["q25_ns"] <= r["median_ns"] <= r["q75_ns"] <= r["maximum_ns"]):
                        raise ValueError("invalid benchmark sample")
                    ops[r["operation"]] = r
                before = check_programs(row["bpf_before"], off_programs)
                if (before != check_programs(row["bpf_after"], off_programs)
                        or (fingerprints is not None and before != fingerprints)):
                    raise ValueError(f"{host}/{mode}/{name} attached programs changed")
                fingerprints = before
                data[name] = dict(elapsed_ns=elapsed,
                    collectors={role: collector_delta(before, row["collector_after"][role], info["tick_hz"], elapsed)
                                for role, before in row["collector_before"].items()},
                    counters_before=counters(row["bpf_before"]), counters_after=counters(row["bpf_after"]))
            if len(ops) != 14:
                raise ValueError("incomplete operation inventory")
            health = info.get("terminal", {})
            storage = health.get("storage", {})
            terminals = {p.parent.name: load(p) for pattern in ("capture/*/collector-terminal.json", "capture/*/terminal.json")
                         for p in sorted(folder.glob(pattern))}
            sessions[mode] = dict(root=str(folder), release=info["release"], kernel=info["kernel"],
                boot_id=info["boot_id"], workload_sha256=info["workload_sha256"], cells=data, operations=ops,
                program_tags=fingerprints, source_terminals=terminals,
                filesystem_ring_capacity_bytes=info["profile"].get("filesystem_ring_capacity_bytes", 262144),
                collector_cpu_affinity=info["profile"].get("recording_policy", {}).get("cpu_affinity"),
                workload_affinity=info["workload_affinity"], artifacts=info["artifacts"],
                source_stderr={p.parent.name: p.read_text(errors="replace") for p in sorted(folder.glob("capture/*/collector.stderr"))},
                collector_exit_codes=health.get("collector_exit_codes"), capture_complete=health.get("capture_lifecycle_complete"),
                raw_sources_finalized=health.get("raw_sources_finalized"), capture_errors=health.get("errors"),
                missing_delivery_terminals=sorted(storage.get("streams", {}).keys() -
                                                  storage.get("archive_terminal_receipts", {}).keys()),
                hook_restored=info["predecessor_before"] == info["predecessor_after"])
        if set(sessions) != expected_modes:
            raise ValueError(f"{host} micro blocks pending: {expected_modes-set(sessions)}")
        for mode, cell in sessions.items():
            if cell["workload_sha256"] != sessions["full"]["workload_sha256"]:
                raise ValueError(f"{host}/{mode} workload binary differs")
            for role, tags in cell["program_tags"].items():
                if tags != sessions["full"]["program_tags"].get(role):
                    raise ValueError(f"{host}/{mode}/{role} native program tags differ from FULL")
        reports[host] = sessions
    return reports, files


def application(temp: Path) -> tuple[dict, list[Path]]:
    planned = arms()
    results = {}
    files = []
    jobs = set()
    for arm in planned:
        root = temp / arm["id"]
        result = load(root / "attempt.json")
        if any(result.get(key) != value for key, value in arm.items()):
            raise ValueError("arm differs from fixed schedule")
        job = result.get("job")
        if job is not None and job in jobs:
            raise ValueError("reused job")
        jobs.add(job)
        files.extend(p for p in sorted(root.rglob("*")) if p.is_file())
        for name, digest in result["files_sha256"].items():
            if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"arm evidence changed: {name}")
        health = {}
        for host, path in result["receipts"].get("native_audits", {}).items():
            audit_file = Path(path)
            files.append(audit_file)
            audit = load(audit_file)
            health[host] = dict(sources=audit.get("sources"), capture=audit.get("capture_terminal"),
                                stderr=audit.get("stderr_tails"), errors=audit.get("errors"))
        measured = {}
        for before in root.glob("metrics-before-*.json"):
            after = root / before.name.replace("-before-", "-after-", 1)
            if not after.is_file():
                continue
            a, b = load(before), load(after)
            if a["host"] != b["host"] or a["tick_hz"] != b["tick_hz"]:
                raise ValueError("collector sampling host differs")
            elapsed = b["monotonic_ns"]-a["monotonic_ns"]
            measured[a["host"]] = dict(interval_ns=elapsed, kernel_schedstats=[a["sched_schedstats"], b["sched_schedstats"]],
                collectors={r: collector_delta(v, b["metrics"][r], a["tick_hz"], elapsed)
                            for r, v in a["metrics"].items()}, counters_before=counters(a["bpf"]),
                counters_after=counters(b["bpf"]))
        try:
            secondary = phases(root, result)
        except (OSError, KeyError, ValueError) as error:
            secondary = dict(error=str(error))
        results[arm["id"]] = dict(result, native_audits=health, metrics=measured, phases=secondary)
    contrasts = {}
    for route in ("noaa", "lammps"):
        for setting in ("full", "core"):
            rows = [r for r in results.values() if r["workload"] == route and r["setting"] == setting]
            pairs = [paired([r for r in rows if r["pair"] == i]) for i in range(1, 4)]
            valid = [p["slowdown_percent"] for p in pairs if p["valid"]]
            differences = [p["difference_ns"] for p in pairs if p["valid"]]
            contrasts[route+"-"+setting] = dict(pairs=pairs, valid=len(valid),
                mean_percent=statistics.mean(valid) if valid else None, range_percent=[min(valid), max(valid)] if valid else None,
                mean_difference_ns=statistics.mean(differences) if valid else None,
                range_difference_ns=[min(differences), max(differences)] if valid else None)
    return dict(arms=results, paired=contrasts), files


def s3_diagnostic(base: Path, receipt: dict) -> dict:
    import tarfile
    import struct
    from .network_socket_operation_v03 import _RECORD

    archive = base / "ambit-worker-profiles-isc-s3-e1/sealed-inputs/white-lion-node4.tar.gz"
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    if not any(isinstance(v, dict) and v.get(str(archive)) == sha for v in receipt.values()):
        raise ValueError("S3 archive differs from the committed receipt")
    counted = tcp_lmp = eagain = 0
    diagnostic = None
    with tarfile.open(archive, "r|gz") as tar:
        for member in tar:
            if member.name.endswith("/network-transfer/collector.stderr"):
                diagnostic = tar.extractfile(member).read().decode()
            if member.name.endswith("/network-transfer/events.raw"):
                with tar.extractfile(member) as stream:
                    while block := stream.read(16384 * _RECORD.size):
                        for fields in _RECORD.iter_unpack(block):
                            if fields[0] != 3 or fields[2] != _RECORD.size:
                                raise ValueError("unexpected historical socket ABI")
                            counted += 1
                            if fields[31][:fields[28]] == b"lmp" and fields[18] == 6 and fields[17] in (5, 6):
                                tcp_lmp += 1
                                eagain += int(fields[17] == 6 and fields[14] == 11)
    if not diagnostic or not counted:
        raise ValueError("missing S3 diagnostics")
    detail = next(line for line in diagnostic.splitlines() if ": loss-detail " in line)
    buckets = {key: int(n) for key, n in re.findall(r"(\w+)=(\d+)", detail)}
    if (buckets.get("detail_unsupported_socket_type") != 1 or buckets.get("detail_capture_failures") != 1
            or any(v for k,v in buckets.items() if k not in ("detail_unsupported_socket_type", "detail_capture_failures"))
            or "unsupported-type family=10 type=3 protocol=58 operation=5 " not in diagnostic
            or "unsupported-type-summary total=1 reported=1 unreported=0" not in diagnostic):
        raise ValueError("S3 detailed diagnosis does not match the retained counters and tuple")
    return dict(archive_sha256=sha, records=counted, bytes=counted*_RECORD.size,
                tcp_send_receive_with_comm_lmp=tcp_lmp, lmp_tcp_eagain_receives=eagain,
                collector_stderr=diagnostic, loss_detail=buckets, scope="S3 node 4 whole capture")


def publish(folder: Path) -> None:
    from .isc_e1_overhead import save
    temp = Path("temp")
    historic = Path("review/isc27_v4/stage_d")
    expected, location = (historic / "contract.sha256").read_text().strip().split("  ")
    if hashlib.sha256(Path(location).read_bytes()).hexdigest() != expected:
        raise ValueError("the frozen revision 3 contract differs from Stage D")
    micros, micro_inputs = micro(temp)
    macro, macro_inputs = application(temp)
    controls = s3_diagnostic(temp, load(Path("review/isc27_v4/stage_d/receipt.json")))
    historic_timings, historic_inputs = historical_phases(temp, historic)
    test_log = temp / "isc-stage-p-portable-02.log"
    test_text = test_log.read_text()
    tests = dict(outcome=test_text.strip().splitlines()[-1],
                 failures=re.findall(r"^FAILED (tests/\S+)", test_text, re.MULTILINE))
    failures = {}
    for log in sorted(temp.glob("isc-p0-*.log")):
        contents = log.read_text(errors="replace").splitlines()
        errors = [line for line in contents if line.startswith(("[ERROR]", "fatal:"))]
        if errors:
            failures[str(log)] = errors[:3]
    restored = {setting: load(temp / f"isc-overhead-preflight-e1-p0-{setting}-rest.json")
                for setting in ("full", "core")}
    def hook_state(check):
        return {row["host"]: {k: v for k, v in row.items() if k != "available_bytes"} for row in check["hosts"]}
    for setting, check in restored.items():
        original = load(temp / f"isc-overhead-preflight-e1-p0-{setting}-orig.json")
        if check["scheduler_snapshot"] or hook_state(check) != hook_state(original):
            raise ValueError(f"{setting} predecessor restoration differs")
    result = dict(schema="ambit.isc-performance-baseline/v1", micro=micros, macro=macro, s3=controls,
                  stage_d_phases=historic_timings, failed_micro_attempts=failures, restored=restored, portable_tests=tests)
    out = folder / "results.json"
    save(out, result)
    lines = ["# Stage P observer baseline", "", "Microbenchmark times are median nanoseconds per operation. "
             "Each cell has 100,000 timed samples after 1,000 warm-up operations. Quartiles and collector "
             "counters are in the results file. These are within-run distributions. The network sensors cover "
             "the host cgroup and descendants. Their counters include background traffic and the operator's "
             "session. Each paired socket loop makes 101,000 sends and 101,000 receives including warm-up. "
             "The local-file loop reuses one 4 KiB region in the page cache. Timings use CLOCK_MONOTONIC.", ""]
    for host, settings in micros.items():
        lines.extend(["## " + host, "", "| Operation | OFF | Full | Minus transfer | Minus DNS | Core |",
                      "| --- | ---: | ---: | ---: | ---: | ---: |"])
        for op in settings["off"]["operations"]:
            lines.append("| " + op + " | " + " | ".join(str(settings[s]["operations"][op]["median_ns"])
                                                         for s in SELECTION) + " |")
        lines.extend(["", "Each accepted block restored its preceding hook. Native terminal closure was " +
                      ", ".join(f"{s}={settings[s]['capture_complete']}" for s in SELECTION if s != "off") + ".", ""])
        for level, block in settings.items():
            if level == "off" or block["capture_complete"]:
                continue
            source_failures = [f"{role} had {t.get('ring_reservation_failures')} ring reservation failures and "
                        f"{t.get('pending_update_failures')} pending update failures among "
                        f"{t.get('kernel_operations_observed')} operations"
                        for role, t in block["source_terminals"].items() if block["collector_exit_codes"].get(role)]
            lines += [f"- {level} had incomplete capture. " + ". ".join(source_failures) +
                      f". Missing delivery terminals were {block['missing_delivery_terminals']}. Its timings include this loss.", ""]
    lines.extend(["## Fixed scientific routes", "", "Times cover the foreground scientific step including launch. "
                  "Collector snapshots span preparation and dispatch as well. Peak RSS is the process-lifetime high-water mark. "
                  "A missing wake-up rate means the kernel did not export the per-thread counter.",
                  "", "| Route / setting | Pair | OFF s | ON s | Difference s | Slowdown % |",
                  "| --- | ---: | ---: | ---: | ---: | ---: |"])
    for key, value in macro["paired"].items():
        for i, p in enumerate(value["pairs"], 1):
            times = ["—" if p[field] is None else f"{p[field]/1e9:.6f}" for field in ("off_ns", "on_ns", "difference_ns")]
            percent = "—" if p["slowdown_percent"] is None else f"{p['slowdown_percent']:+.2f}"
            lines.append("| " + " | ".join((key, str(i), *times, percent)) + " |")
    lines.append("")
    for key, value in macro["paired"].items():
        if value["valid"]:
            lo, hi = value["range_percent"]
            lines.append(f"- {key} had {value['valid']}/3 valid pairs. Mean slowdown was "
                         f"{value['mean_percent']:+.2f}% (range {lo:+.2f}% to {hi:+.2f}%). "
                         f"The mean paired difference was {value['mean_difference_ns']/1e9:+.6f} s.")
        else:
            lines.append(f"- {key} had no valid pairs.")
    lines += ["", "### Expectation that did not hold", ""]
    for route in ("noaa", "lammps"):
        full, core = (macro["paired"][route+"-"+s] for s in ("full", "core"))
        if full["valid"] == core["valid"] == 3:
            baseline = [statistics.mean(p["off_ns"] for p in group["pairs"])/1e9 for group in (full, core)]
            change = "higher" if core["mean_percent"] > full["mean_percent"] else "lower"
            lines += [f"The three {route.upper()} core pairs had {change} mean paired slowdown than the three full "
                      f"pairs ({core['mean_percent']:.2f}% and {full['mean_percent']:.2f}%). Their OFF arms also "
                      f"differed. Mean OFF times were {baseline[1]:.3f} s in the core cohort and {baseline[0]:.3f} s "
                      "in the full cohort. The separate cohorts give descriptive comparisons.", ""]
    for arm in macro["arms"].values():
        if not arm["verified"]:
            lines.append(f"- {arm['id']} was invalid. {arm['reason']}")
    incomplete = []
    for arm in macro["arms"].values():
        for host, audit in arm["native_audits"].items():
            closure = audit["capture"] or {}
            storage = closure.get("storage", {})
            missing = sorted(storage.get("streams", {}).keys() - storage.get("archive_terminal_receipts", {}).keys())
            exits = {role: rc for role, rc in closure.get("collector_exit_codes", {}).items() if rc != 0}
            if not closure.get("capture_lifecycle_complete") or exits or missing or audit["errors"]:
                reasons = []
                for role in exits:
                    terminal = (audit["sources"] or {}).get(role) or {}
                    details = (audit["stderr"] or {}).get(role) or ""
                    nonzero = [f"{k}={v}" for line in details.splitlines() if ": loss-detail " in line
                               for k,v in re.findall(r"(\w+)=(\d+)", line) if int(v)]
                    reasons.append(f"{role} had {terminal.get('ring_reservation_failures')} ring drops, "
                                   f"{terminal.get('pending_update_failures')} aggregate update failures "
                                   f"and detailed failure counters {nonzero}")
                incomplete.append(f"- {arm['id']} on {host} had collector exits {exits}, missing delivery "
                                  f"terminals {missing} and audit errors {audit['errors']}. " + ". ".join(reasons))
    lines.extend(["", "## Application capture health", ""])
    lines.extend(incomplete or ["All audited ON-arm captures closed with zero collector failures and all expected delivery terminals."])
    lines.extend(["", "## Interpretation", ""])
    integration = [v for v in historic_timings.values() if "total_integration_loop_seconds" in v]
    deltas = []
    for pair in range(1, 4):
        loops = {v["mode"]: v["total_integration_loop_seconds"] for v in integration if v["pair"] == pair}
        deltas.append(loops["ON"] - loops["OFF"])
    lines += ["In the three historical Stage D T001 pairs, the two LAMMPS integration loops themselves took "
              + ", ".join(f"{d:+.3f} s" for d in deltas)
              + " longer with the observer. Part of the overhead occurred during the simulation. The remaining "
              "foreground time also includes MPI setup, application work outside the two loops and teardown.", ""]
    for host, settings in micros.items():
        def delta(name):
            return settings["full"]["operations"][name]["median_ns"]-settings["minus-transfer"]["operations"][name]["median_ns"]
        lines.append(f"- B1 on {host}. FULL minus FULL without transfer was {delta('file_read'):+d} ns per "
                     f"file read, {delta('file_write'):+d} ns per file write, {delta('pipe_read'):+d} ns per "
                     f"pipe read and {delta('tcp_recv'):+d} ns per TCP receive. Each contrast includes capture and delivery.")
        if delta("file_read") > 0:
            lines.append(f"  At that file-read difference, 0.25 s corresponds to roughly "
                         f"{250_000_000/delta('file_read'):,.0f} serial reads. The application runs do not establish "
                         "such a count on the critical path.")
    lines += ["", f"- B2. The S3 node 4 failure was one unsupported raw IPv6 send. The component counters reported zero "
              f"detail-map update failures and zero entry capture failures. Among {controls['records']:,} records, "
              f"{controls['tcp_send_receive_with_comm_lmp']:,} were TCP sends or receives with process name lmp, including "
              f"{controls['lmp_tcp_eagain_receives']:,} receives returning EAGAIN. This rejects map exhaustion as the "
              "diagnosis for that loss. Capacity under other levels of concurrency remains unmeasured.",
              "- B3. The four generic descriptor syscall returns reach a candidate delete before checking scope. "
              "Both target hosts observe the root cgroup for network traffic. No out-of-scope savings are identifiable here.",
              "- B4. The qualified E1 raw syscall-exit handler performs its pending-write lookup on every syscall return. "
              "All four enabled configurations retain E1. P0 supplies no isolated estimate of its cost."]
    lines += ["", "The socket-only replacement has a compatibility gate. A regression test varied only the numeric "
              "descriptor on the same socket receive. The socket identity stayed constant and the normalized operation "
              "ID changed. The 400-byte v0.4 record already carries Unix pathname context. Dropping the descriptor "
              "or reusing that layout would change what existing readers can establish. The qualified transfer source "
              "has no sendmmsg or recvmmsg syscall admission. Adding their per-message operations would also change the "
              "population counted by the sensor."]
    for host, settings in micros.items():
        full = settings["full"]
        counts = {role: (sum(c["collectors"][role]["cpu_seconds"] for c in full["cells"].values()),
                         max(c["collectors"][role]["peak_rss_kib"] for c in full["cells"].values()))
                  for role in full["program_tags"]}
        affinity = (f"configured CPU allowance {full['collector_cpu_affinity']}" if full["collector_cpu_affinity"] is not None
                    else "inherited scheduler placement (the release specifies no CPU allowance)")
        lines.extend(["", f"- B5 on {host}. The {len(counts)} native collectors used {affinity} and a "
                      f"{full['filesystem_ring_capacity_bytes']:,}-byte filesystem ring. Process and filesystem ring polling wakes on data and "
                      "has a 1 ms timeout. Native collector CPU seconds and peak KiB by role follow. The "
                      "intervals cover the eight workload blocks, excluding attachment and shutdown.",
                      "", "| Collector | CPU s | Peak KiB |", "| --- | ---: | ---: |"])
        lines.extend(f"| {r} | {cpu:.2f} | {rss:,} |" for r, (cpu, rss) in counts.items())
        tcp = full["cells"]["tcp"]
        wire = tcp["collectors"]["network-transfer"]["io_delta"]
        lines += ["", f"The transfer collector made {wire['syscw']:,} write syscalls for {wire['wchar']:,} bytes "
                  f"during the FULL TCP cell on {host}. The counter comes from the collector process itself. "
                  "Its current callback issues one output write per accepted frame."]
    lines.extend(["", "FULL and core differ in both DNS and lifecycle/transfer. Their scientific route comparison "
                  "cannot isolate one of those sources. The tables compare short foreground steps. Scaling with "
                  "application duration requires a separate measurement. "
                  "Open failures, pending operations, source closure, and recording and delivery failures retain their "
                  "original meanings. Disabled sources cannot answer questions that require their evidence.",
                  "", "The first login OFF setup failed before timing because bpftool was unavailable. The accepted "
                  "attempts used a read-only libbpf inventory. Each instrumented micro setting has its attached programs "
                  "checked against the OFF inventory. Both macro cohorts restored the original five passive hooks.",
                  "", "The portable suite ran against the working tree including the E1 candidate tests. Outcome was "
                  f"{tests['outcome']}. The seven registry tests also failed before Stage P because their run selectors "
                  "had expired. The collector wake-up counter was unavailable with kernel scheduler statistics disabled. "
                  "Context switch counts are provided separately. The cluster checks recorded Slurm queue and hook state.",
                  "", "To replay from the retained evidence, run "
                  "`python3.11 -m src.ambit.isc_perf_report --destination temp/isc-p0-review-replay` "
                  "from this checkout with a fresh destination. The receipt binds the release manifests, binaries, "
                  "raw timing inputs and rendered outputs."])
    with (folder / "summary.md").open("x") as f:
        f.write("\n".join(lines)+"\n")
    code = [Path("src/ambit") / f for f in ("isc_perf_bpf.c", "isc_perf_macro.py", "isc_perf_micro_schedule.py",
            "isc_perf_probe.py", "isc_perf_release.py", "isc_perf_report.py", "isc_perf_workload.c",
            "slurm_observer_capture.py", "network_channel_dynamic_capture.py", "observer_source_health.py",
            "isc_e1_overhead.py", "isc_noaa_overhead_arm.py", "network_operation_normalizer.py",
            "sensors/network/network_socket_operation_abi_v03.h", "sensors/network/network_socket_transfer_v03.bpf.c",
            "sensors/network/network_connect_qualification_collector_v01.c")]
    code += [Path("deploy/ansible") / f for f in ("isc_perf_micro_v01.yml", "isc_perf_snapshot_v01.yml",
             "isc_perf_stage_v01.yml", "isc_noaa_overhead_arm_v01.yml", "isc_e1_lammps_overhead_arm_v01.yml",
             "noaa_oisst_observer_control_v01.yml", "isc_scenario_stage_c_restore_v01.yml",
             "files/slurm_observer_session_v01.py", "slurm_observer_session_activate_v01.yml",
             "slurm_observer_session_audit_v01.yml", "isc_observer_overhead_preflight_v01.yml")]
    code += [Path("tests/ambit") / f for f in ("test_isc_perf_workload.py", "test_isc_perf_macro.py",
             "test_isc_perf_report.py", "test_observer_source_health.py", "test_network_operation_normalizer.py")]
    evidence = micro_inputs + macro_inputs + [p for pattern in (
        "isc-p0-*.log", "isc-p0-macro/*.json", "obs-stage-isc-p0-*.json", "obs-stage-isc-e1-native-001-*.json",
        "isc-overhead-preflight-*p0*.json", "ambit-worker-profiles-isc-p0*/*.json",
        "obs-live-worker-profiles-isc-p0*-*.json", "isc-stage-p-runtime.pyz", "isc-stage-p-staging-01.log",
        "ambit-worker-profiles-isc-s3-e1/sealed-inputs/white-lion-node4.tar.gz") for p in temp.glob(pattern)]
    evidence.extend([*historic_inputs, test_log, temp / "isc-stage-p-focused-03.log",
                     Path("CODEX_PROMPT_STAGE_P_PERFORMANCE.md")])
    evidence.extend([historic / "receipt.json", historic / "native_qualification.json",
                     historic / "overhead" / "design.json", historic / "overhead" / "results.json"])
    def pins(paths):
        return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(set(paths))}
    manifests = {p.stem: load(p) for p in evidence if p.name.startswith(
        ("obs-stage-isc-p0-", "obs-stage-isc-e1-native-001-"))}
    save(folder / "receipt.json", dict(code_sha256=pins(code), inputs_sha256=pins(evidence),
        stage_d_exec_source_sha256={k: v for k,v in load(historic / "receipt.json")["code_sha256"].items()
                                    if k.startswith("src/ambit/sensors/process_lifecycle/successful_exec")},
        contract_sha256=expected, contract_sha256_unchanged=hashlib.sha256(Path(location).read_bytes()).hexdigest() == expected,
        outputs_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in (out, folder / "summary.md", folder / "design.md")},
        releases={k: dict(release_id=v["release_id"], artifacts_sha256=v["artifacts"]) for k,v in manifests.items()}))


if __name__ == "__main__":
    import argparse
    import shutil
    canonical = Path("review/isc27_v4/stage_p/p0_baseline")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, help="replay into a fresh alternative directory")
    output = parser.parse_args().destination
    if output is not None:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
        shutil.copyfile(canonical / "design.md", output / "design.md")
    publish(output if output is not None else canonical)
