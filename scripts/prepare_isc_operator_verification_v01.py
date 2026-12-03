"""Independently verify the sealed Prompt 3B operator release."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from src.ambit.attributed_operations import encode, publication
from src.ambit.network_socket_record_decoder import socket_record_bytes
from src.ambit.schemas.network_sensor_records import NetworkOperation, NetworkTransport
from src.ambit.schemas.process_sensor_records import ExitEvent
from src.ambit.storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record
from src.ambit.storage.jsonl_process_sensor_records import decode_process_sensor_stream
from src.ambit.worker_profile_replay import (
    _native_notices, _rank_process_intervals, _socket_records_for_pids, _verified_members,
)

RELEASE = Path("temp/isc-propagation-corrected-release/manifest.json")
RELEASE_PIN = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
REFERENCE = Path("temp/isc-operator-questions-bounds-v2")
REFERENCE_PIN = "2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294"
V1 = Path("temp/isc-operator-questions-canonical-v01")
V1_PIN = "92317bd2d0433e62ed424aedb1173e35c5dba2a7280d5b39d33c510a15d5d8ab"
CONTRACT = Path("docs/ambit/isc_operator_questions_v2.json")
MODES = ("ordinary", "full", "withheld")
TRANSFER = "proxy_positive_transfer"


def require(condition: bool, problem: str) -> None:
    if not condition:
        raise ValueError(problem)


def digest(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def pinned(path: Path, pin: str) -> bytes:
    raw = path.read_bytes()
    require(digest(raw) == pin, f"checksum mismatch for {path}")
    return raw


def load(path: Path, pin: str) -> dict:
    return json.loads(pinned(path, pin))


def products(root: Path, receipt_pin: str) -> tuple[dict, dict[str, bytes]]:
    receipt = load(root / "receipt.json", receipt_pin)
    return receipt, {name: pinned(root / name, pin) for name, pin in receipt["products"].items()}


def indexed(report: dict) -> dict:
    rows = {(row["trial"], row["question"], encode(row["unit"])): row for row in report["rows"]}
    require(len(rows) == len(report["rows"]), "duplicate operator question row")
    return rows


def port(event) -> int | None:
    peer = event.remote_endpoint
    return peer.port if peer and peer.address == b"127.0.0.1" and peer.port in {18380, 18381, 18382} else None


def decode_channel(data: dict, name: str, pids: set[int], receipt: dict) -> tuple[list, bool]:
    context = decode_network_sensor_record(data[f"{name}/context.jsonl"])
    width = socket_record_bytes(context)
    raw = data[f"{name}/events.raw"]
    count = len(raw) // width
    terminal = receipt["audit"]["capture_terminal"]["storage"]["streams"][name]
    replay = receipt["replay"]["sources"][name]
    require(not len(raw) % width and len(raw) == replay["native_bytes"]
            and count == terminal["records_written"] == replay["record_count"]
            and terminal["status"] == "eof" and terminal["pending_bytes"] == 0
            and terminal["storage_terminal_sha256"] == replay["archive_terminal_sha256"],
            f"unclosed raw socket stream {name}")
    health = receipt["replay"]["native_source_audit"]["sources"][name]
    accounting = health["health"]
    require(accounting["events_written"] == count, f"socket health count differs for {name}")
    losses = ("abi_records_rejected", "pending_misses", "pending_update_failures",
              "ring_reservation_failures", "userspace_write_failures")
    clean = health["status"] == "clean"
    require(clean == (health["collector_exit_code"] == 0 and not any(accounting[key] for key in losses)),
            f"socket loss and disposition disagree for {name}")
    return list(_socket_records_for_pids(raw, width, pids)), clean


def observed_connections(window: dict, connects: list, transfers: list) -> tuple[list, list]:
    """Independent event join, iterating transfers rather than invoking the answer scorer."""
    pid, cgroup, start, end = (window[k] for k in ("pid", "cgroup", "exec_boot_ns", "exit_boot_ns"))

    def worker_event(event) -> bool:
        return (event.tgid == pid and event.cgroup_id == cgroup and event.transport == NetworkTransport.TCP
                and start <= event.entry_boot_ns <= event.exit_boot_ns <= end and port(event) is not None)

    inventory = [(n, event) for n, event in connects if worker_event(event)
                 and event.operation == NetworkOperation.CONNECT and event.result_errno in (0, 115)]
    by_socket = defaultdict(list)
    for n, event in inventory:
        by_socket[(event.network_namespace_inode, event.socket_cookie)].append((n, event))
    witnesses = defaultdict(list)
    for n, event in transfers:
        if not (worker_event(event) and event.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE)
                and event.result_errno == 0 and (event.bytes_transferred or 0) > 0):
            continue
        eligible = [(i, c) for i, c in by_socket[(event.network_namespace_inode, event.socket_cookie)]
                    if c.exit_boot_ns <= event.entry_boot_ns]
        if not eligible:
            continue
        i, connect = max(eligible, key=lambda pair: pair[1].exit_boot_ns)
        if any(later.entry_boot_ns < event.exit_boot_ns for j, later in by_socket[
                (event.network_namespace_inode, event.socket_cookie)] if j != i
               and later.entry_boot_ns >= connect.exit_boot_ns):
            continue
        witnesses[i].append(dict(record=n, direction=event.operation.value, bytes=event.bytes_transferred,
                                 peer_port=port(event)))
    plain = [dict(connection_record=n, network_namespace_inode=event.network_namespace_inode,
                  socket_cookie=event.socket_cookie, peer_port=port(event)) for n, event in inventory]
    positive = [dict(op, transfer_records=witnesses[op["connection_record"]]) for op in plain
                if op["connection_record"] in witnesses]
    return sorted(plain, key=encode), sorted(positive, key=encode)


def audit_noaa(release: dict, report: dict, old: dict) -> tuple[list, dict]:
    edition = release["inputs"]["editions"]["noaa"]
    root = Path(edition["root"])
    history = load(root / "workflows/noaa/history/history.json", edition["history"])["trials"]
    pins = load(root / "evidence/campaign-lock.json", edition["campaign"])["sealed"]
    answers, prior = indexed(report), indexed(old)
    rows, totals, affected, owned = [], Counter(), set(), set()
    observed_units = set()
    for trial, a in report["population"].items():
        if a["workflow"] != "noaa":
            continue
        resource = history[trial]["footprint"]["resources"].get("worker-image-lifetime", {})
        windows_by_host = defaultdict(list)
        for window in resource.get("observations", []):
            windows_by_host[window["host"]].append(window)
        require(set(resource.get("expected", [])) == {w["unit"] for w in resource.get("observations", [])},
                f"lifetime denominator differs for {trial}")
        for host, windows in windows_by_host.items():
            run = trial.removesuffix("/agent")
            base = f"{run}/sealed-inputs/{host}"
            receipt = load(root / "evidence" / (base + ".json"), pins[base + ".json"])
            archive_pin = pins[base + ".tar.gz"]
            require(receipt["archive"]["sha256"] == archive_pin, f"campaign pin differs for {base}")
            data, member_pins = _verified_members(root / "evidence" / (base + ".tar.gz"), receipt,
                                                  run.removeprefix("ambit-"))
            boot = receipt["audit"]["binding"]["boot_id"]
            terminal = json.loads(data["capture-terminal.json"])
            require(terminal == receipt["audit"]["capture_terminal"] and terminal["boot_id"] == boot
                    and terminal["source_host"] == host, f"archive boot differs for {base}")
            execs = decode_trusted_successful_exec_stream(data["success/events.jsonl"])[1:-1]
            exec_by_sequence = {event.sequence: event for event in execs}
            life = decode_process_sensor_stream(data["process/events.jsonl"])
            exits = {r.common.sequence: r for r in life if isinstance(getattr(r, "event", None), ExitEvent)}
            notices = _native_notices(data["notices.jsonl"], host, boot)
            intervals, _ = _rank_process_intervals(life, execs, notices)
            pids = {w["pid"] for w in windows}
            connects, connect_clean = decode_channel(data, "network-connect", pids, receipt)
            transfers, transfer_clean = decode_channel(data, "network-transfer", pids, receipt)
            require(connect_clean, f"partial connect inventory at {base}")
            if not transfer_clean:
                affected.add(trial)
            for w in windows:
                identity = (int(w["job"]), 0, w["rank"])
                label = "/".join(map(str, identity))
                rank = trial, label
                require(rank not in observed_units and w["boot"] == boot
                        and all(member_pins[k] == v for k, v in w["source_sha256"].items()), f"wrong rank scope {rank}")
                observed_units.add(rank)
                ex, stop = exec_by_sequence[w["exec_record"]], exits[w["exit_record"]]
                require((ex.tgid, ex.cgroup_id, ex.boot_ns, ex.observed_argv) == (
                    w["pid"], w["cgroup"], w["exec_boot_ns"], tuple(v.encode() for v in w["argv"]))
                    and (stop.event.pid, stop.common.cgroup_id, stop.common.boot_ns) == (
                        w["pid"], w["cgroup"], w["exit_boot_ns"])
                    and any(start <= ex.boot_ns < end and end == stop.common.boot_ns and key == identity
                            for start, end, key in intervals[w["pid"]])
                    and any((n["job_id"], n["step_id"], n["global_task_id"], n["task_pid"], n["callback_ns"]) ==
                            (*identity, w["task_pid"], w["task_entry_ns"]) for n in notices),
                    f"exec-to-exit or SPANK provenance differs for {rank}")
                inventory, positive = observed_connections(w, connects, transfers)
                for item in inventory:
                    key = host, boot, member_pins["network-connect/events.raw"], item["connection_record"]
                    require(key not in owned, f"proxy connect shared by ranks: {key}")
                    owned.add(key)
                obs, count = len(inventory), len(positive)
                upper = count if transfer_clean else obs
                value = count if upper == count else None
                withheld = 0 if obs == 0 else None
                key = trial, TRANSFER, encode(label)
                modes = answers[key]["answers"]
                for mode, lower, hi, val in (("ordinary", 0, None, None), ("full", count, upper, value),
                                             ("withheld", 0, obs, withheld)):
                    answer = modes[mode]
                    require((answer["lower"], answer["upper"], answer["value"], answer["status"]) ==
                            (lower, hi, val, "resolved" if val is not None else "unresolved"),
                            f"{rank} {mode} bounds differ from native audit")
                for mode in ("full", "withheld"):
                    answer = modes[mode]
                    require(sorted(answer["connection_inventory"], key=encode) == inventory
                            and sorted(answer["operations"], key=encode) == (positive if mode == "full" else [])
                            and answer["stream_sha256"]["network-connect/events.raw"] ==
                            member_pins["network-connect/events.raw"], f"{rank} {mode} native addresses differ")
                require(modes["full"]["stream_sha256"]["network-transfer/events.raw"] ==
                        member_pins["network-transfer/events.raw"]
                        and modes["full"]["source_coverage"] == {
                            "connect": "complete", "transfer": "complete" if transfer_clean else "partial"}
                        and modes["withheld"]["source_coverage"] == {"connect": "complete", "transfer": "withheld"},
                        f"coverage or transfer pin differs in {rank}")
                formerly_unresolved = prior[key]["answers"]["full"]["status"] == "unresolved"
                require(formerly_unresolved == (not transfer_clean), f"v1 did not follow strict coverage in {rank}")
                totals.update(lifetimes=1, full_exact=int(value is not None), distinct_positive=count,
                              strict_transfer=int(transfer_clean), withheld_exact_zero=int(withheld == 0),
                              withheld_unresolved=int(withheld is None), full_new_zero=int(formerly_unresolved and value == 0),
                              full_new_positive=int(formerly_unresolved and value == 1))
                rows.append(dict(trial=trial, unit=label, host=host, process=w, archive=base + ".tar.gz",
                                 archive_sha256=archive_pin, receipt_sha256=pins[base + ".json"],
                                 connect_stream_sha256=member_pins["network-connect/events.raw"],
                                 transfer_stream_sha256=member_pins["network-transfer/events.raw"],
                                 connects=inventory, positive=positive, strict_transfer=transfer_clean,
                                 formerly_unresolved=formerly_unresolved,
                                 answers=dict(ordinary=None, full=value, withheld=withheld)))
    require(observed_units == {(r["trial"], r["unit"]) for r in report["rows"]
                               if r["question"] == TRANSFER and r["eligible"]}, "NOAA audit cohort differs")
    expected = dict(lifetimes=176, full_exact=176, distinct_positive=89, strict_transfer=162,
                    withheld_exact_zero=87, withheld_unresolved=89, full_new_zero=8, full_new_positive=6)
    require(dict(totals) == expected and len(affected) == 6, f"unexpected NOAA totals: {totals}, {affected}")
    return rows, dict(totals, ordinary_exact=0, partial_transfer_trials=sorted(affected))


def changes(old: dict, new: dict) -> tuple[list[dict], dict]:
    before, after = indexed(old), indexed(new)
    require(before.keys() == after.keys() and old["population"] == new["population"],
            "operator row identities or assigned population changed")
    changed = []
    mode_counts = Counter()
    metadata = Counter()
    for key, row in before.items():
        revised = after[key]
        if row == revised:
            continue
        require(row["eligible"] and row["question"] == TRANSFER, f"unexpected change in {key[:2]}")
        for mode in MODES:
            a, b = (r["answers"][mode] for r in (row, revised))
            metadata[mode] += int(a != b)
            if (a["status"], a["value"]) == (b["status"], b["value"]):
                continue
            require(a["status"] == "unresolved" and b["status"] == "resolved"
                    and mode in {"full", "withheld"}, f"unexpected semantic change for {key}, {mode}")
            mode_counts[mode] += 1
            changed.append(dict(trial=row["trial"], question=row["question"], unit=row["unit"], mode=mode,
                                previous=dict(status=a["status"], value=a["value"]),
                                corrected={k: b[k] for k in ("status", "value", "lower", "upper", "reason",
                                                            "source_coverage", "sources")}))
    require(mode_counts == {"full": 14, "withheld": 87} and metadata == dict.fromkeys(MODES, 176),
            "per-mode comparison disagrees with expected reconciliation")
    return changed, dict(changed_semantic_answers=dict(mode_counts), changed_answer_records=dict(metadata),
                         unchanged_other_questions=sum(r["question"] != TRANSFER for r in before.values()))


def cross_checks(release: dict, report: dict, controls: dict) -> dict:
    from src.ambit.noaa_campaign_result import check_job
    from src.ambit.study_provenance import archive_members
    from src.ambit.study_rank_runtime_ablation import ordinary_step_evidence
    from src.ambit.study_site_policy import accepted

    population = report["population"]
    require(len(population) == 80, "primary cohort must have 80 assignments")
    require({trial for trial, a in population.items() if a["workflow"] == "trajectory"} ==
            {f"ambit-worker-profiles-traj-t{i}/agent" for i in range(301, 321)}, "wrong LAMMPS cohort")
    for workflow in ("noaa", "heat", "trajectory", "ensemble"):
        require(Counter((a["block"], a["profile"]) for a in population.values() if a["workflow"] == workflow) ==
                {(f"{workflow}-{n:02d}", profile): 1 for n in range(1, 6) for profile in "ABCD"}, "incomplete block grid")
    core = release["canonical_replay"]
    root = Path(core["root"])
    core_receipt = load(root / "receipt.json", core["receipt_sha256"])

    def core_rows(name: str):
        filename = name + ".json"
        pin = core["product_sha256"][filename]
        require(core_receipt["products"][filename] == pin, f"canonical receipt differs for {filename}")
        return load(root / filename, pin)["rows"]

    a = core_rows("assignments")
    require(set(a) == set(population), "corrected assignment inventory differs")
    closures = [key for key, row in a.items() if row["submissions"]["closed_zero"]]
    require(len(closures) == 15 and sum(row["science"] == "fail" for row in a.values()) == 10,
            "lost a closed or failed assignment")
    observed = indexed(report)
    raw_placements, raw_acq = {}, {}
    for workflow, edition in release["inputs"]["editions"].items():
        path = Path(edition["root"]) / "evidence"
        lock = load(path / "campaign-lock.json", edition["campaign"])
        for trial, slot in population.items():
            if slot["workflow"] != workflow:
                continue
            relative = trial.removesuffix("/agent") + "/agent-records.tar.gz"
            archive_pin = lock["sealed"][relative]
            members = archive_members(pinned(path / relative, archive_pin))
            jobs = accepted(members)
            require(len(jobs) == a[trial]["submissions"]["accepted"], f"accepted job count differs for {trial}")
            counts, placements = ordinary_step_evidence(path / relative, archive_pin, set(map(int, jobs)))
            require(len(placements) == sum(counts.values()), f"incomplete ordinary placement for {trial}")
            for rank, host in placements.items():
                label = "/".join(map(str, rank))
                raw_placements[trial, label] = host
                row = observed[trial, "placement", encode(label)]
                require(all(row["answers"][mode]["value"] == host for mode in MODES),
                        f"ordinary rank placement differs for {trial}/{label}")
            if workflow != "noaa":
                continue
            for job, prefix in jobs.items():
                count = counts[int(job)]
                verdict = check_job(dict(job_id=job, rank_count=count), {"source": prefix}, members)
                for rank in range(count):
                    label = f"{job}/0/{rank}"
                    row = observed[trial, "validated_acquisition", encode(label)]
                    expectation = None
                    if verdict["passed"]:
                        result = json.loads(members[prefix + f"work/worker-{rank}.json"])
                        expectation = [{"date": item["date"], "sha256": item["sha256"]} for item in result["days"]
                                       if result["input_sources"][item["date"]] == "archive"]
                    raw_acq[trial, label] = expectation
                    require(all(row["answers"][mode]["value"] == expectation for mode in MODES),
                            f"NOAA worker result differs for {trial}/{label}")
    require(len(raw_placements) == 687 and len(raw_acq) == 176
            and sum(v is not None for v in raw_acq.values()) == 88
            and sum(bool(v) for v in raw_acq.values()) == 40, "rank or acquisition denominator differs")

    def links(rows: list[dict], trial: str | None = None) -> dict:
        return {(trial or row["trial"], encode([row["level"], row["next"], row["unit"]])): row["prior"]
                for row in rows if row["state"] == "confirmed"}

    ordinary = {key: prior for row in core_rows("source_removal") if row["mode"] == "ordinary"
                for key, prior in links(row["retained_retry_edges"], row["trial"]).items()}
    full = links(core_rows("retries"))
    actual = {(row["trial"], encode(row["unit"])): row["answers"]["full"]["value"]
              for row in report["rows"] if row["question"] == "reissue" and row["eligible"]}
    require(len(actual) == 261 and actual == full == ordinary, "rank-independent retry ledger differs")

    files = [r["answers"]["full"] for r in report["rows"] if r["question"] == "backing_open" and r["eligible"]]
    positive = [r for r in files if r["value"]]
    empty = [r for r in files if r["value"] == []]
    require(len(files) == 263 and len(positive) == 218 and len(empty) == 42
            and all(r["sources"] and r["occurrences"] for r in positive)
            and all(r["sources"] and r["complete_native_scope"] for r in empty),
            "backing-open inventory, coverage or evidence differs")

    oracle = {Path(name).name: load(Path("temp") / name, pin) for name, pin in controls["heat_oracle"].items()}
    plan, receipt = oracle["plan.json"], oracle["fixed-execution.json"]
    runs = json.loads(receipt["stdout"])
    require(receipt["rc"] == 0 and runs["plan"] == plan, "fixed PETSc plan differs")
    seeds, fixed_jobs = {}, set()
    for setup, run in zip(plan["cases"], runs["cases"], strict=True):
        job = run["job_id"]
        backing = run["input_objects"][{"direct": "project", "staged": "staged"}[setup["route"]]]
        require(backing["sha256"] == plan["seed"]["sha256"] and run["verdict"]["passed"],
                f"fixed PETSc input or science mismatch for {job}")
        fixed_jobs.add(job)
        for rank in range(plan["allocation"]["ranks"]):
            seeds[job, rank] = backing["inode"]
    fixed = [r for r in controls["heat"] if r["unit"][0] == "seed"]
    require(len(fixed) == len(seeds) == 16 and fixed_jobs == {"14839", "14840"},
            "fixed control population differs")
    for row in fixed:
        expected = seeds[tuple(row["unit"][1:])]
        require(row["expected"] == row["answers"]["full"]["value"] == expected
                and row["answers"]["ordinary"]["value"] is None
                and row["answers"]["withheld"]["value"] is None, "fixed PETSc backing identity differs")

    return dict(assignments=len(population), no_accepted_job=sorted(closures), failed_science=10,
                placements=len(raw_placements), same_obligation_links=len(actual),
                file_questions=dict(eligible=len(files), resolved=len(positive) + len(empty),
                                    positive=len(positive), covered_absence=len(empty)),
                validated_noaa=dict(eligible=len(raw_acq), resolved=88, archive=40, project_or_staged=48),
                fixed_petsc=dict(seed_identities=len(seeds), jobs=sorted(fixed_jobs)))


def verify(left: Path, right: Path, output: Path) -> dict:
    from src.ambit.study_operator_questions import paper

    release = load(RELEASE, RELEASE_PIN)
    reference, expected = products(REFERENCE, REFERENCE_PIN)
    first, data = products(left, REFERENCE_PIN)
    second, repeated = products(right, REFERENCE_PIN)
    require(first == second == reference and data == repeated == expected, "fresh replays differ from the tested revision")
    require(first["release_sha256"] == RELEASE_PIN, "tested replay uses the wrong campaign manifest")
    pinned(CONTRACT, first["contract_sha256"])
    for path, pin in first["reader_sha256"].items():
        pinned(Path(path), pin)
    _, v1 = products(V1, V1_PIN)
    old, new = (json.loads(raw["paired-answers.json"]) for raw in (v1, data))
    summary = json.loads(data["summary.json"])
    controls = json.loads(data["fixed-controls.json"])
    native, noaa = audit_noaa(release, new, old)
    difference, comparison = changes(old, new)
    cross = cross_checks(release, new, controls)

    # Independently check the three displayed counts before calling the paper renderer.
    cell, = [r for r in summary["cells"] if r["workflow"] == "noaa" and r["question"] == TRANSFER]
    require(cell["resolved"] == {"ordinary": noaa["ordinary_exact"], "full": noaa["full_exact"],
                                 "withheld": noaa["withheld_exact_zero"]}, "summary and native audit disagree")
    rendered = paper(summary["cells"], controls, summary["command"]).encode()
    require(rendered == data["paper-table.md"], "paper table differs from verified machine input")

    results = {
        "noaa-native-audit.json": encode(dict(summary=noaa, rows=native)),
        "formerly-unresolved.json": encode([r for r in native if r["formerly_unresolved"]]),
        "v1-v2-differences.json": encode(dict(summary=comparison, rows=difference)),
        "paper-table.md": rendered,
    }
    acceptance = dict(schema="ambit.isc-operator-verification/v1", canonical=str(left), repeated=str(right),
                      tested=str(REFERENCE), receipt_sha256=REFERENCE_PIN, v1_receipt_sha256=V1_PIN,
                      study_manifest_sha256=RELEASE_PIN, contract_sha256=first["contract_sha256"],
                      reader_sha256=first["reader_sha256"], product_sha256=first["products"],
                      verifier_sha256=digest(Path(__file__).read_bytes()),
                      noaa=noaa, cross_checks=cross, comparison=comparison,
                      verification_products={name: digest(raw) for name, raw in results.items()})
    with publication(output) as target:
        for name, raw in results.items():
            (target / name).write_bytes(raw)
        (target / "acceptance.json").write_bytes(encode(acceptance))
    return dict(noaa=noaa, comparison=comparison, cross_checks=cross)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.left, args.right, args.output), sort_keys=True))
