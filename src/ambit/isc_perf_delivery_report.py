"""Recompute the Stage P3 delivery report from sealed streams and native trials."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile

from .isc_perf_delivery_equivalence import ROLES
from .isc_perf_delivery_sweep import RATES
from .isc_perf_micro_schedule import accepted, fixed_cells
from .isc_perf_probe import HOSTS, MODES as WORKLOADS
from .isc_perf_report import check_programs, collector_delta, counters, load

TEMP = Path("temp")
REVIEW = Path("review/isc27_v4/stage_p/p3_delivery")
MODES = ("off", "full", "default")
CONTRACT = Path("docs/ambit/isc_view_questions_v3.json")


def pin(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


def enabled(mode: str) -> set[str]:
    if mode == "off":
        return set()
    if mode == "default":
        return set(ROLES) - {"network-transfer"}
    if mode == "full":
        return set(ROLES)
    raise ValueError(f"unknown profile {mode}")


def closure(mode: str, capture: dict, terminals: dict, diagnostics: dict, *,
            channels_expected: set[str] | None = None) -> dict:
    expected = enabled(mode) if channels_expected is None else channels_expected
    storage = capture.get("storage") or {}
    streams = storage.get("streams", {})
    receipts = storage.get("archive_terminal_receipts", {})
    exits = capture.get("collector_exit_codes", {})
    channels = {}
    clean = bool(capture.get("capture_lifecycle_complete") and capture.get("raw_sources_finalized")
                 and capture.get("stop_reason") == "requested" and not capture.get("errors")
                 and storage.get("archive_publication_complete_for_closed_streams") and not storage.get("errors")
                 and set(streams) == set(receipts) == set(exits) == expected)
    for role in ROLES:
        if role not in expected:
            channels[role] = dict(status="disabled", ring_reservation_failures=None)
            continue
        t = terminals.get(role, {})
        s, receipt = streams.get(role, {}), receipts.get(role, {})
        loss = t.get("ring_reservation_failures")
        terminal_clean = t.get("disposition", t.get("status")) in ("clean", "stopped")
        delivered = bool(receipt and receipt.get("stream_id") == s.get("stream_id")
                         and receipt.get("terminal_sha256") == s.get("storage_terminal_sha256"))
        good = (type(loss) is int and loss == 0 and terminal_clean and exits.get(role) == 0
                and delivered and s.get("status") == "eof" and s.get("pending_bytes") == 0)
        clean = clean and good
        channels[role] = dict(status=("clean" if good else "incomplete" if t else "missing"),
            ring_reservation_failures=loss, native_terminal=t, collector_exit=exits.get(role),
            archive_receipt=receipt or None, records_archived=s.get("records_written"),
            delivery_diagnostic=diagnostics.get(role))
    return dict(channels=channels, zero_loss=clean if expected else None,
                capture_complete=capture.get("capture_lifecycle_complete"),
                raw_sources_finalized=capture.get("raw_sources_finalized"),
                filesystem_queue_health=capture.get("filesystem_output_health"),
                missing_delivery_terminals=sorted(expected-set(receipts)), errors=capture.get("errors"),
                storage_errors=storage.get("errors"))


def bounds(rows: list[dict]) -> dict | None:
    valid = [r for r in rows if r.get("zero_loss") and r.get("slowest_operations_per_second") is not None]
    if not valid:
        return None
    best = max(valid, key=lambda row: row["slowest_operations_per_second"])
    return dict(tested_lower_bound_ops_s=best["slowest_operations_per_second"], offered=best["offered"])


def tails(records: dict) -> dict:
    out = {}
    for role, value in records.items():
        doc = value["record"]
        if role not in ("process", "success") or doc["record_kind"] != ("health" if role == "process" else "terminal"):
            continue
        out[role] = doc["payload"]
    return out


def placement(mode: str, host: str, raw: dict) -> None:
    cpu = [15] if host == HOSTS[0] else [1]
    if (raw.get("workload") != [0] or raw.get("observer") != cpu or
            set(raw.get("collector_threads", {})) != enabled(mode) or
            any(not tids or any(mask != cpu for mask in tids.values()) for tids in raw["collector_threads"].values())):
        raise ValueError(f"invalid effective placement {host}/{mode}")


def live_ring_counts(raw: dict) -> dict:
    result = {}
    for role, maps in counters(raw).items():
        values = [bank["ring_reservation_failures"] for table in maps.values()
                  for bank in table["counters"].values() if "ring_reservation_failures" in bank]
        if values:
            result[role] = sum(values)
    return result


def diagnostic(content: str) -> dict | None:
    entries = re.findall(r"^ambit-delivery written=(\d+) short_writes=(\d+) storage_errno=(\d+)$", content, re.M)
    if len(entries) != 1:
        return None
    return dict(zip(("reported_bytes", "short_writes", "storage_errno"), map(int, entries[0]), strict=True))


def read_grid(archive: Path, host: str, mode: str, expected: dict, off_programs: list, tags: dict) -> list:
    cells = []
    with tarfile.open(archive, "r:gz") as src:
        items = {}
        for member in src:
            if not member.isfile() or member.name in items:
                raise ValueError("unexpected rate evidence member")
            items[member.name] = src.extractfile(member).read()
    for index, offered in enumerate(RATES):
        files = {k.split("/", 1)[1]: v for k,v in items.items() if k.startswith(f"{index}/")}
        execution = json.loads(files["execution.json"])
        if execution["offered"] != offered:
            raise ValueError("offered rate differs from the original schedule")
        capture = json.loads(files["report.json"]) if "report.json" in files else {}
        cell = dict(host=host, mode=mode, offered=offered, worker_rc=execution["rc"], error=capture.get("error"),
                    stderr=execution["stderr"], input_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()})
        data = json.loads(files["rate.json"]) if "rate.json" in files else {}
        if capture and (capture["host"] != host or capture["mode"] != mode or capture["release"] != expected["release_id"]
                        or capture["artifacts"] != expected["artifacts"]):
            raise ValueError("rate evidence release differs from manifest")
        if "placement.json" in files:
            actual = json.loads(files["placement.json"])
            placement(mode, host, actual)
            cell["placement"] = actual
        terminal = tails(execution.get("native_tails", {}))
        for name, payload in files.items():
            parts = name.split("/")
            if len(parts) == 3 and parts[0] == "capture" and parts[2] in ("collector-terminal.json", "terminal.json"):
                terminal[parts[1]] = json.loads(payload)
        diagnostics = {r:diagnostic(files.get(f"capture/{r}/collector.stderr", b"").decode(errors="replace")) for r in enabled(mode)}
        cell["health"] = closure(mode, capture.get("terminal", {}), terminal, diagnostics)
        cell["tail_error"] = execution.get("native_tail_error")
        cell["zero_loss"] = False if enabled(mode) else None
        cell["slowest_operations_per_second"] = None
        if data and not execution["rc"] and not data["rc"]:
            if (data["offered_round_trips_per_second"] != offered or len(data["bins"]) != 3
                    or any(b["elapsed_ns"] < 5_000_000_000 or b["round_trips"] <= 0 for b in data["bins"])
                    or capture["predecessor_after"] != capture["predecessor_before"]):
                raise ValueError("rate sample or restored hook differs")
            inventory_complete = True
            for key in ("bpf_before", "bpf_after"):
                fingerprints = check_programs(data[key], off_programs)
                if not set(fingerprints) <= enabled(mode) or any(t != tags[r] for r,t in fingerprints.items()):
                    raise ValueError("rate program inventory differs from qualified FULL configuration")
                inventory_complete = inventory_complete and set(fingerprints) == enabled(mode)
                cell[key] = counters(data[key])
            for role, observed in live_ring_counts(data["bpf_after"]).items():
                cell["health"]["channels"][role]["last_live_ring_reservation_failures"] = observed
            if "placement" not in cell:
                raise ValueError("rate workload placement is missing")
            if mode == "off" and any(p["tag"] in {tag for vs in tags.values() for tag in vs}
                                     for p in json.loads(files["bpf-off.json"])):
                raise ValueError("rate OFF includes a measured program")
            bins = [dict(b, operations_per_second=2*b["round_trips"]*1e9/b["elapsed_ns"]) for b in data["bins"]]
            cell.update(bins=bins, slowest_operations_per_second=min(b["operations_per_second"] for b in bins),
                        mean_operations_per_second=2e9*sum(b["round_trips"] for b in bins)/sum(b["elapsed_ns"] for b in bins),
                        workload_sha256=capture["workload_sha256"], workload_source_sha256=capture["workload_source_sha256"],
                        full_inventory_at_both_boundaries=inventory_complete,
                        zero_loss=(cell["health"]["zero_loss"] and inventory_complete) if enabled(mode) else None)
            if mode == "full" and cell["zero_loss"]:
                obs = terminal["network-transfer"]["events_written"]
                if obs < sum(b["round_trips"] for b in bins)*2:
                    cell.update(zero_loss=False, coverage_error="fewer native transfer records than completed benchmark operations")
        cells.append(cell)
    return cells


def load_micro_cell(folder: Path, name: str, expected: set, off: list, known_tags: dict) -> dict:
    row = load(folder / (name + ".json"))
    if row["rc"] or row["start_ns"] >= row["end_ns"]:
        raise ValueError(f"failed timed operation in {folder}/{name}")
    states = []
    for phase in ("before", "after"):
        state = check_programs(row["bpf_"+phase], off)
        if not set(state) <= expected or any(known_tags.get(r, v) != v for r,v in state.items()):
            raise ValueError("unexpected kernel source in microbenchmark")
        known_tags.update(state)
        states.append(state)
    before, after = states
    if not set(after) <= set(before):
        raise ValueError("a new program appeared mid-workload")
    hz = load(folder / "report.json")["tick_hz"]
    elapsed = row["end_ns"] - row["start_ns"]
    for op in row["operations"]:
        if not (op["iterations"] == 100000 and op["warmup"] == 1000 and
                0 <= op["q25_ns"] <= op["median_ns"] <= op["q75_ns"] <= op["maximum_ns"]):
            raise ValueError("invalid microbenchmark iterations or interval")
    return dict(operations=row["operations"], start_sources=sorted(before), end_sources=sorted(after),
                starts_with_profile=set(before)==expected, finishes_with_profile=set(after)==expected,
                collectors={r:collector_delta(row["collector_before"][r], row["collector_after"][r], hz, elapsed)
                            for r in after}, counters_before=counters(row["bpf_before"]),
                counters_after=counters(row["bpf_after"]))


def micro_health(folder: Path, mode: str) -> dict:
    extraction = folder / "native-tail-extraction.json"
    native = load(extraction) if extraction.exists() else {}
    terminal = tails(json.loads(native["stdout"])) if native.get("rc") == 0 else {}
    paths = (list(folder.glob("capture/*/collector-terminal.json")) + list(folder.glob("capture/*/terminal.json")))
    terminal.update({p.parent.name:load(p) for p in paths})
    diagnostics = {p.parent.name:diagnostic(p.read_text(errors="replace")) for p in folder.glob("capture/*/collector.stderr")}
    health = closure(mode, load(folder / "report.json").get("terminal", {}), terminal, diagnostics)
    for name in WORKLOADS:
        path = folder / (name + ".json")
        if path.exists():
            sample = load(path)
            for phase in ("bpf_before","bpf_after"):
                for role, observed in live_ring_counts(sample[phase]).items():
                    health["channels"][role]["last_live_ring_reservation_failures"] = observed
    return health


def micro_results() -> tuple[dict, list[Path]]:
    outcomes = {}
    evidence = []
    for host in HOSTS:
        blocks = {}
        for mode in MODES:
            selection = [p for p in TEMP.glob(f"isc-p3-*/{host}") if accepted(p.parent, host, mode)]
            if len(selection) != 1:
                raise ValueError(f"{host}/{mode} requires one completed fixed workload")
            blocks[mode], = selection
        off = load(blocks["off"] / "bpf-off.json")
        tags = {}
        output = {}
        for mode, folder in blocks.items():
            info = load(folder / "report.json")
            actual = load(folder / "placement.json")
            placement(mode, host, actual)
            cells = {w:load_micro_cell(folder, w, enabled(mode), off, tags) for w in WORKLOADS}
            ops = {op["operation"]:op for cell in cells.values() for op in cell["operations"]}
            if len(ops) != 14:
                raise ValueError("incomplete operation inventory")
            health = micro_health(folder, mode)
            output[mode] = dict(root=str(folder), release=info["release"], workload_sha256=info["workload_sha256"],
                                placement=actual, operations=ops, cells=cells, health=health)
            evidence.extend(p for p in folder.rglob("*") if p.is_file())
        if set(tags) != set(ROLES) or len({b["workload_sha256"] for b in output.values()}) != 1:
            raise ValueError("mixed microbenchmark program or workload population")
        outcomes[host] = dict(blocks=output, full_program_tags=tags)
    return outcomes, evidence


def fleet() -> dict:
    from .observer_capture_storage import decode_recording_policy
    result = {}
    for host in (HOSTS[0], *(f"white-lion-node{i}" for i in range(1,17))):
        observed = load(TEMP / "isc-p3-inventory" / f"{host}.json")
        if observed["host"] != host:
            raise ValueError("CPU inventory belongs to a different host")
        cpu = max(map(int, observed["cpus"]))
        if observed["cpus"][str(cpu)]["thread_siblings_list"] != str(cpu):
            raise ValueError("placement requires a whole guest core")
        policy = dict(load(TEMP / f"obs-stage-isc-p3-r3-full-{HOSTS[0] if host == HOSTS[0] else HOSTS[1]}.json")
                      ["capture_profile"]["recording_policy"], cpu_affinity=[cpu])
        if host == HOSTS[0]:
            manifests = {m:load(TEMP / f"obs-stage-isc-p3-r3-{m}-{host}.json") for m in ("full","default")}
            storage_exists = None
        else:
            installed = load(TEMP / "isc-p3-fleet" / f"{host}.json")
            if installed["activated"] or installed["host"] != host or installed["cpu"] != cpu:
                raise ValueError(f"{host} inactive release receipt differs")
            manifests = installed["releases"]
            storage_exists = installed["storage_exists"]
        for m, release in manifests.items():
            reference = load(TEMP / f"obs-stage-isc-p3-r3-{m}-{HOSTS[0] if host == HOSTS[0] else HOSTS[1]}.json")
            if (release["artifacts"] != reference["artifacts"] or release["activation"] != "disabled"
                    or release["capture_profile"]["recording_policy"] != policy or
                    release["capture_profile"].get("source_selection") != reference["capture_profile"].get("source_selection")):
                raise ValueError(f"{host}/{m} staged manifest disagrees")
        result[host] = dict(guest_cpus=observed["cpus"], scheduler=observed["slurm"], linux_isolated=observed["isolated"],
                            recording_policy=decode_recording_policy(policy), measured_in_p3=host in HOSTS,
                            inactive_releases={m:v["release_id"] for m,v in manifests.items()},
                            configured_storage_exists=storage_exists, scheduler_reservation_verified=False)
    return result


def supplements(micros: dict) -> tuple[list, list[Path]]:
    from .isc_perf_delivery_supplement import needed
    result, files = [], []
    for host, mode, workload, name in needed():
        root = TEMP / f"isc-p3-{name}" / host
        info = load(root / "report.json")
        standard = micros[host]["blocks"][mode]
        if (info["release"] != standard["release"] or info["workload_sha256"] != standard["workload_sha256"]
                or info["predecessor_after"] != info["predecessor_before"]):
            raise ValueError(f"{name} supplemental input differs")
        off = load(Path(micros[host]["blocks"]["off"]["root"]) / "bpf-off.json")
        actual = load(root / "placement.json")
        placement(mode, host, actual)
        cell = load_micro_cell(root, workload, enabled(mode), off, micros[host]["full_program_tags"])
        if not cell["starts_with_profile"]:
            raise ValueError(f"{name} supplemental measurement did not start with the requested sources")
        result.append(dict(host=host, mode=mode, workload=workload, root=str(root), cell=cell,
                           health=micro_health(root, mode), placement=actual))
        files.extend(p for p in root.rglob("*") if p.is_file())
    return result, files


def failures(micros: dict) -> list:
    rows = []
    used = {Path(c["root"]).parent.name for host in micros.values() for c in host["blocks"].values()}
    for log in sorted(TEMP.glob("isc-p3-*.log")):
        if log.stem in used or log.stem.startswith("isc-p3-s-"):
            continue
        reports = list((TEMP / log.stem).glob("*/report.json"))
        if reports:
            root = reports[0].parent
            info = load(reports[0])
            rec = load(root / "execution.json")
            capture = info.get("terminal", {})
            rows.append(dict(attempt=log.stem, host=info["host"], mode=info["mode"], release=info["release"],
                   rc=rec.get("rc"), capture_errors=capture.get("errors"), exits=capture.get("collector_exit_codes"),
                   sources={p.parent.name:load(p) for p in root.glob("capture/*/*terminal.json")},
                   filesystem_output_health=capture.get("filesystem_output_health"),
                   completed_cells=[w for w in WORKLOADS if (root/(w+".json")).is_file()],
                   reason=info.get("error", "pilot OFF on an earlier runtime"), stderr=rec.get("stderr"),
                   live_executable_witnesses=[load(p) for p in root.glob("network-identity-*.json")]))
        else:
            error_lines = [l for l in log.read_text(errors="replace").splitlines() if "[ERROR]" in l or "fatal:" in l or '"assertion":' in l]
            rows.append(dict(attempt=log.stem, reason="setup failed before workload output", errors=error_lines))
    return rows


def summary(data: dict, tests: str) -> str:
    verified = [s for s in data["equivalence"]["streams"] if s["control"] != "isc-s3-e1"]
    lines = ["# P3 delivery review", "", "**Stage E promotion is on hold.** The delivery comparison passed for "
             f"{sum(x['records'] for x in verified):,} records ({sum(x['bytes'] for x in verified):,} bytes) "
             "from one fixed NOAA RF914 and one fixed LAMMPS T001 control. All 60 host/channel streams match "
             "their sealed input and direct output byte for byte, including four empty NOAA streams. An additional Stage D successful-exec stream "
             "containing site sbatch first-write records also matched. These tests replay the same serialized records "
             "through each writer. They establish byte and order preservation at the output boundary.", "",
             "All sixteen numbered compute hosts have inactive FULL and DEFAULT releases with one collector CPU "
             "in their recording policy. Node 1 uses guest CPU 3. Nodes 2–16 use guest CPU 1. "
             "Node 4 is the compute host used for the accepted P0 baseline. It has two x86-64 guest CPUs, "
             "one thread per guest core, and 15,900 MiB (15.5 GiB) of Slurm-configured memory. The filesystem "
             "ring capacity was 16 MiB. The measured login profiles use CPU 15. The live checks read every collector thread’s affinity "
             "and placed the load generator on CPU 0 in all three profiles. Slurm still offers both CPUs on nodes "
             "2–16 for jobs. Reserving one would leave one application CPU on each of the four fixed-route nodes, "
             "where the existing route places two ranks. The eight-rank route and scheduler allocation have not "
             "been requalified. These measurements establish isolated single-worker behavior. "
             "Nodes 1–3 also lack the local spool and shared archive directories specified by the staged profiles.", "",
             "## Sustained loopback TCP", "", "| Host | Profile | Highest verified sustained rate (operations/s) | "
             "Offered round trips/s at that point | Clean trials |", "| --- | --- | ---: | ---: | ---: |"]
    for host in HOSTS:
        for mode in MODES:
            grid = data["rates"][host][mode]
            best = grid["bound"]
            if mode == "off":
                value = max((x["slowest_operations_per_second"] or 0 for x in grid["trials"]), default=0)
                lines.append(f"| {host} | OFF | {value:,.0f} (application only) | — | — |")
            else:
                value = f"{best['tested_lower_bound_ops_s']:,.0f}" if best else "none verified"
                target = ("unpaced" if best["offered"] == 0 else f"{best['offered']:,}") if best else "—"
                good = sum(r["zero_loss"] is True for r in grid["trials"])
                lines.append(f"| {host} | {mode.upper()} | {value} | {target} | {good}/6 |")
    lines += ["", "Each round trip contains one 4 KiB send and one matching receive. Each row uses the lowest "
              "achieved rate across three consecutive five-second intervals of the selected trial. These are "
              "observed lower bounds on the tested grid. Loss refers to enabled channels with a clean native "
              "terminal, zero ring reservation failures and a matching archive receipt. OFF measures throughput "
              "without telemetry. DEFAULT cannot measure transfer loss. The rate data include every offered and "
              "achieved rate, loss counter, delivery outcome and trial with incomplete evidence.", "",
              "## P0 microbenchmarks repeated", "",
              "Median elapsed nanoseconds per operation follow. Each timed cell has 100,000 samples after "
              "1,000 warm-up iterations. Results JSON includes the 25th and 75th percentiles and both source "
              "inventories. A dagger marks a collector exit during the timed workload. A star marks a fresh "
              "supplemental capture used because a preceding workload had already lost a collector. "
              "Timings with native losses remain visible.", ""]
    # Put all rates with any incomplete channel beside their per-source counts.
    loss_lines = ["## Incomplete sustained-rate trials", "",
                  "| Host | Profile | Offered round trips/s | Process | Success | Filesystem | Connect | DNS | Transfer | Missing delivery receipts |",
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for host in HOSTS:
        for mode in ("full","default"):
            for trial in data["rates"][host][mode]["trials"]:
                if trial["zero_loss"]:
                    continue
                health = trial["health"]
                row = []
                for role in ROLES:
                    ch = health["channels"][role]
                    count = ch["ring_reservation_failures"]
                    if count is not None:
                        row.append(f"{count:,}")
                    elif ch["status"] == "disabled":
                        row.append("off")
                    else:
                        observed = ch.get("last_live_ring_reservation_failures")
                        row.append("unknown" if observed is None else f"≥{observed:,}")
                missing = ", ".join(health["missing_delivery_terminals"]) or "none"
                loss_lines.append(f"| {host} | {mode.upper()} | {trial['offered'] or 'unpaced'} | " +
                                  " | ".join(row) + f" | {missing} |")
    loss_lines += ["", "A lower-bound symbol gives the last live kernel counter when the producer’s terminal "
                   "could not be authenticated. Every clean trial in the preceding table had zero terminal ring "
                   "reservation failures for every enabled source.", ""]
    at = lines.index("## P0 microbenchmarks repeated")
    lines[at:at] = loss_lines
    for host in HOSTS:
        blocks = data["micro"][host]["blocks"]
        lines += [f"### {host}", "", "| Operation | OFF | FULL | DEFAULT |", "| --- | ---: | ---: | ---: |"]
        for family in WORKLOADS:
            for op in blocks["off"]["cells"][family]["operations"]:
                name = op["operation"]
                values = []
                for mode in MODES:
                    cell = blocks[mode]["cells"][family]
                    extra = next((r for r in data["supplemental_micro"] if
                                  (r["host"],r["mode"],r["workload"]) == (host,mode,family)), None)
                    if extra:
                        cell = extra["cell"]
                    val, = (r["median_ns"] for r in cell["operations"] if r["operation"] == name)
                    values.append(f"{val:,}" + ("*" if extra else "") + ("†" if not cell["finishes_with_profile"] else ""))
                lines.append(f"| {name} | " + " | ".join(values) + " |")
        lines += ["", "| Mixed block | Process | Success | Filesystem | Connect | DNS | Transfer | Capture closed cleanly | Delivery receipts missing |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"]
        for mode in MODES:
            health = blocks[mode]["health"]
            values = [str(health["channels"][r]["ring_reservation_failures"]) if
                      health["channels"][r]["ring_reservation_failures"] is not None else
                      ("off" if health["channels"][r]["status"] == "disabled" else "unknown") for r in ROLES]
            missing = ", ".join(health["missing_delivery_terminals"]) or "none"
            clean = "off" if mode == "off" else ("yes" if health["capture_complete"] else "no")
            lines.append(f"| {mode.upper()} | " + " | ".join(values) + f" | {clean} | {missing} |")
        lines += ["", "Counts come from each producer at closure. Process and successful-exec counts come from "
                  "authenticated last segments. A disabled channel has no loss estimate.", ""]
    lines += ["## Effect on delivery writes", ""]
    for host, delta in data["tcp_transfer_collector_io"].items():
        if delta["p3"]:
            before, after = delta["p0"], delta["p3"]
            lines += [f"- During the FULL TCP workload on {host}, the transfer collector issued "
                      f"{after['syscw']:,} write syscalls for {after['wchar']:,} bytes in P3. "
                      f"P0 recorded {before['syscw']:,} writes for {before['wchar']:,} bytes. "
                      "The byte totals include successfully delivered traffic from the node-wide collector."]
    lines += ["", "P0 used different CPU placement. This comparison describes write aggregation. "
              "End-to-end scientific slowdown requires paired application runs on the chosen Stage E placement.", ""]
    for host in HOSTS:
        for mode in ("full","default"):
            health = data["micro"][host]["blocks"][mode]["health"]
            queue = health.get("filesystem_queue_health") or {}
            counts = queue.get("counters", {})
            if counts.get("overflow_failures"):
                lines += [f"In the {mode.upper()} mixed block on {host}, the filesystem writer reported "
                          f"{counts['overflow_failures']} queue overflow" + ("" if counts["overflow_failures"] == 1 else "s") +
                          f", with {counts['written_bytes']:,} bytes "
                          "written. Zero filesystem ring reservation failures can coexist with this userspace loss.", ""]
    lines += ["## Expectations that did not hold", "",
              "The first fleet inventory hit a privilege-escalation timeout. Its read-only retry succeeded across "
              "all 17 hosts. Two early login FULL attempts stopped at the executable identity check before timing. "
              "A subsequent FULL setup referenced an unissued candidate manifest, and an initial DEFAULT setup "
              "rejected the length of its run name. These pre-workload failures are retained separately in the results.", "",
              "The native login mixed stress block overflowed the filesystem output queue. Attempt 04 recorded "
              "one queue overflow after 29,519,616 accepted bytes. The sampling harness originally lost the rest of "
              "that block when the process exited. Recovery retained the failure and measured the source population "
              "at both boundaries of each subsequent workload. The rate grid uses fresh captures to keep losses "
              "at one offered rate from disqualifying another rate.", "",
              "A single collector CPU exposed a launch race. During setup, the child still exposed the Python "
              "interpreter through procfs. The launcher now waits for that transition before its existing UID "
              "and executable digest checks. A synchronous filesystem collector also legitimately emits an empty "
              "async-queue diagnostic. Its native terminal and archive receipt remain mandatory.", "",
              "The accepted P0 transfer and exec kernel objects are retained. The P1 return hook and P2 socket "
              "redesign were excluded. DEFAULT omits the combined transfer/lifecycle collector. FULL supplies "
              "that selective comparison. Application slowdown on a reserved-core eight-rank route remains unmeasured.", "",
              "## Verification", "", f"The portable suite reported {tests}. "
              "The seven pre-existing native-run registry failures concern expired selectors. "
              "Writer fault tests cover timeout, close, full buffer, EINTR, short writes, zero writes and ENOSPC. "
              "The receipt binds the release artifacts, native reports, raw input controls and per-host placement. "
              "Regenerate this review with the retained inputs using "
              "`python3.11 -m src.ambit.isc_perf_delivery_report --destination /path/to/fresh-directory`.", ""]
    return "\n".join(lines)


def publish(output: Path) -> None:
    expected_contract = load(Path("review/isc27_v4/stage_p/p0_baseline/receipt.json"))["contract_sha256"]
    if pin(CONTRACT) != expected_contract:
        raise ValueError("revision 3 contract differs")
    output.mkdir(parents=True, exist_ok=True)
    for filename in ("design.md", "equivalence.json"):
        if output.resolve() != REVIEW.resolve():
            with (output / filename).open("xb") as file:
                file.write((REVIEW / filename).read_bytes())
    equiv = load(output / "equivalence.json")
    if len(equiv["streams"]) != 61 or not equiv["byte_identical"]:
        raise ValueError("incomplete exact-byte controls")
    evidence = []
    for row in equiv["streams"]:
        archive = Path(row["archive"])
        if set(row["output_sha256"].values()) != {row["input_sha256"]}:
            raise ValueError("control identity differs")
        if archive not in evidence:
            if pin(archive) != row["archive_sha256"]:
                raise ValueError("archived control changed")
            evidence.extend((archive, Path(str(archive).replace(".tar.gz", ".json"))))
    micros, native_inputs = micro_results()
    extra, more = supplements(micros)
    evidence.extend(native_inputs + more)
    rate_grid = {}
    comparisons = {}
    old_root = Path("review/isc27_v4/stage_p/p0_baseline")
    if pin(old_root / "results.json") != load(old_root / "receipt.json")["outputs_sha256"]["results.json"]:
        raise ValueError("published P0 reference differs")
    baseline = load(old_root / "results.json")["micro"]
    for host in HOSTS:
        blocks = micros[host]["blocks"]
        inventory = load(Path(blocks["off"]["root"]) / "bpf-off.json")
        rates = {}
        for mode in MODES:
            manifest = TEMP / f"obs-stage-isc-p3-r3-{'full' if mode=='off' else mode}-{host}.json"
            tar = TEMP / "isc-p3-rates" / host / (mode + "-a01") / "results.tar.gz"
            trials = read_grid(tar, host, mode, load(manifest), inventory, micros[host]["full_program_tags"])
            if len(trials) != len(RATES):
                raise ValueError("incomplete rate grid")
            rates[mode] = dict(trials=trials, bound=bounds(trials))
            evidence.extend((manifest, tar, tar.parent / "ansible.log"))
        stage_d = load(TEMP / f"obs-stage-isc-e1-native-001-{host}.json")["artifacts"]
        current = load(TEMP / f"obs-stage-isc-p3-r3-full-{host}.json")["artifacts"]
        for role, expected in stage_d.items():
            if role != "runtime.pyz" and not role.endswith("_collector") and current.get(role) != expected:
                raise ValueError(f"{host}/{role} differs from qualified Stage D")
        if baseline[host]["full"]["program_tags"] != micros[host]["full_program_tags"]:
            raise ValueError("live kernel program tags differ from accepted P0")
        rate_grid[host] = rates
        if len({c["workload_sha256"] for value in rates.values() for c in value["trials"] if c.get("bins")}) != 1:
            raise ValueError("rate workload differs between profiles")
        tcp = blocks["full"]["cells"]["tcp"]["collectors"].get("network-transfer")
        comparisons[host] = dict(p0=baseline[host]["full"]["cells"]["tcp"]["collectors"]["network-transfer"]["io_delta"],
                                 p3=tcp["io_delta"] if tcp else None)
    tests = TEMP / "isc-p3-inventory/portable-verified.log"
    test_summary = tests.read_text().strip().splitlines()[-1]
    result = dict(schema="ambit.stage-p3-delivery-review/v1", stage_e_release=None,
                  promotion_status="held: fleet reservation conflicts with fixed eight-rank placement",
                  primary_profile="default", selective_comparison="full", cpu_placement=fleet(),
                  micro=micros, rates=rate_grid, supplemental_micro=extra, earlier_attempts=failures(micros),
                  tcp_transfer_collector_io=comparisons,
                  equivalence=equiv, portable_tests=test_summary)
    write(output / "results.json", result)
    with (output / "summary.md").open("x", encoding="utf-8") as file:
        file.write(summary(result, test_summary))
    evidence.extend([CONTRACT, old_root / "receipt.json", old_root / "results.json", Path("review/isc27_v4/stage_d/receipt.json")])
    for pattern in ("isc-p3-inventory/*.log", "isc-p3-inventory/white-lion*.json", "isc-p3-build-b*/SHA256SUMS",
                    "isc-p3-build-b*/pins*.json", "isc-p3-build-b03/*", "isc-p3-source-b*.tar.gz", "isc-p3-runtime*.pyz",
                    "isc-p3-fleet/*", "isc-p3-*.log", "obs-stage-isc-e1-native-001-*.json", "obs-stage-isc-p3-*.json",
                    "isc-p3-*/white-lion-*/report.json", "isc-p3-*/white-lion-*/execution.json",
                    "isc-p3-*/white-lion-*/network-identity-*.json"):
        evidence.extend(p for p in TEMP.glob(pattern) if p.is_file())
    for attempt in result["earlier_attempts"]:
        evidence.extend(p for p in (TEMP / attempt["attempt"]).rglob("*") if p.is_file())
    code = [*Path("src/ambit").glob("isc_perf_delivery*"), *Path("deploy/ansible").glob("isc_perf_delivery*"),
            *Path("tests/ambit").glob("test_*delivery*"), Path("scripts/prepare_isc_delivery_v01.sh")]
    for name in ("isc_perf_probe.py", "isc_perf_report.py", "isc_perf_release.py", "isc_perf_micro_schedule.py",
                 "isc_perf_bpf.c", "isc_perf_workload.c", "slurm_observer_capture.py", "slurm_observer_release.py",
                 "observer_capture_storage.py", "observer_segment_storage.py"):
        code.append(Path("src/ambit") / name)
    code.extend([Path("deploy/ansible/isc_perf_micro_v01.yml"), Path("deploy/ansible/run_white_lion_ansible.sh")])
    for name in ("test_network_collector_shutdown.py", "test_successful_exec_context_output_c.py",
                 "test_observer_recording_policy.py", "test_slurm_observer_capture.py"):
        code.append(Path("tests/ambit")/name)
    sensor = Path("src/ambit/sensors")
    code += [sensor / "collector_delivery_batch_v01.h", sensor / "collector_async_output_v01.h"]
    for folder, names in (("process_lifecycle", ("collector_main_v01.c","collector_v01.c","stream_writer_v01.c",
            "stream_writer_v01.h","successful_exec_collector_v01.c","successful_exec_identity_v01.bpf.c")),
            ("filesystem", ("filesystem_collector_v01.c",)), ("network", ("network_dns_dynamic_collector_v02.c",
            "network_connect_qualification_collector_v01.c","network_socket_shutdown_collector_v03.c",
            "network_socket_transfer_collector_v03.c","network_socket_transfer_v03.bpf.c"))):
        code.extend(sensor / folder / n for n in names)
    def pins(paths):
        return {str(p):pin(p) for p in sorted(set(paths)) if p.is_file()}
    write(output / "receipt.json", dict(schema="ambit.stage-p3-delivery-receipt/v1",
          contract_sha256=expected_contract, contract_sha256_unchanged=pin(CONTRACT)==expected_contract,
          code_sha256=pins(code), inputs_sha256=pins(evidence),
          releases={h:v["inactive_releases"] for h,v in result["cpu_placement"].items()},
          measured_artifacts={h:load(TEMP/f"obs-stage-isc-p3-r3-full-{h}.json")["artifacts"] for h in HOSTS},
          outputs_sha256={n:pin(output/n) for n in ("design.md","equivalence.json","results.json","summary.md")},
          stage_d_kernel_objects_unchanged=True, live_program_tags_match_p0=True,
          stage_e_release=result["stage_e_release"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=REVIEW)
    publish(parser.parse_args().destination)
