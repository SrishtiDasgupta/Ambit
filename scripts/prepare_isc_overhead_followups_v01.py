"""Publish versioned post-campaign follow-ups from the corrected sealed cohort."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

from src.ambit.attributed_analysis import summarize
from src.ambit.attributed_operations import digest, encode, publication, ref
from src.ambit.study_history import Evidence
from src.ambit.study_history_noaa import worker_windows
from src.ambit.study_operator_questions import load
from src.ambit.study_proxy_transfer import aggregate_bounds, connection_key
from src.ambit.study_stage_proxy import MEASURE
from scripts.prepare_isc_operator_verification_v01 import decode_channel, observed_connections
from src.ambit.worker_profile_replay import _verified_members

RELEASE = Path("temp/isc-propagation-corrected-release/manifest.json")
RELEASE_PIN = "700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a"
OPERATOR = Path("temp/isc-operator-questions-3b-verified")
OPERATOR_PIN = "2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294"
AUDIT = Path("temp/isc-operator-questions-3b-acceptance/noaa-native-audit.json")
STAGE_AUDIT_PIN = "914f5d9b9b1a68a6b907c3ce15746b872d4a72515f5221bdcf8f0af5a7e84d60"
STAGE_SCHEMA = "ambit.isc-noaa-stage-proxy/v1"


def edition(release: dict, workflow: str) -> tuple[Evidence, dict, dict]:
    ed = release["inputs"]["editions"][workflow]
    root = Path(ed["root"])
    lock = load(root / "evidence/campaign-lock.json", ed["campaign"])
    table = load(root / "workflows" / workflow / "table/manifest.json", ed["table"])
    roster = {slot["id"] for block in lock["workflows"][workflow]["blocks"][:5] for slot in block["slots"]}
    if len(roster) != 20:
        raise ValueError(f"{workflow} roster differs from the frozen 20")
    pins = dict(lock["sealed"])
    for name, pin in table["sources"].items():
        if pins.setdefault(name, pin) != pin:
            raise ValueError(f"inconsistent source digest for {name}")
    history = load(root / "workflows" / workflow / "history/history.json", ed["history"])["trials"]
    return Evidence(root / "evidence", pins), {k: table["trials"][k] for k in sorted(roster)}, history


def stage_replay(release: dict) -> dict:
    operator = load(OPERATOR / "receipt.json", OPERATOR_PIN)
    old = load(OPERATOR / "transfer-measurements.json", operator["products"]["transfer-measurements.json"])
    inputs, trials, histories = edition(release, "noaa")
    modes = {"full": set(), "transfer-withheld": {"worker-network-transfer"}, "connect-withheld": {"worker-network"}}
    measures = {mode: {} for mode in modes}
    audits = []
    audit_pin = STAGE_AUDIT_PIN
    audit = load(AUDIT, audit_pin)
    by_trial = defaultdict(list)
    for row in audit["rows"]:
        by_trial[row["trial"]].append(row)
    for trial in trials:
        run = trial.removesuffix("/agent")
        archive = f"{run}/agent-records.tar.gz"
        replay = f"{run}/campaign-replay.json"
        members = inputs.archive(archive)
        cases = inputs.record(ref(replay, "/cases/agent"))
        prior = old["measurements"]["full"][trial]["worker_exit_proxy_connects_with_transfer"]
        for mode, mask in modes.items():
            sources = [ref(archive), ref(replay)]
            if cases["jobs"]:
                resources, native = worker_windows(inputs, run, cases, members, mask | {"worker-filesystem"},
                                                  proxy_bounds=True, scientific_stage_bounds=True)
                sources += native
                result = resources[MEASURE]
                if set(result["rank_answers"]) != set(prior["rank_answers"]):
                    raise ValueError(f"rank population differs for {trial}")
            else:
                history = histories[trial]
                if history["status"] != "no-submission" or history["unresolved_submission"]:
                    raise ValueError(f"no accepted job without reconciled closure in {trial}")
                sources.append(ref(archive, member="journal/trial-end.json"))
                result = dict(rank_answers={}, bounds=aggregate_bounds({}))
            bounds = result["bounds"]
            measures[mode][trial] = {MEASURE: dict(
                total=bounds["value"], subtotal=bounds["lower"], bounds=[bounds["lower"], bounds["upper"]],
                science=trials[trial]["science"], block=trials[trial]["block"], profile=trials[trial]["profile"],
                policy_status=trials[trial]["policy_status"], rank_answers=result["rank_answers"],
                source_coverage=bounds["source_coverage"], sources=sources,
                old_marker_total=prior["total"], old_marker_bounds=prior["bounds"],
                worker_scope=("no workers" if not cases["jobs"] else "accepted workers"))}
        audits.extend(audit_stage(inputs, cases, members, by_trial[trial], measures, trial))

    expected = {"rm208": 10, "rm210": 14, "rm215": 3}
    changed = {trial.split("/")[-2].rsplit("-", 1)[-1]: row[MEASURE]["total"]
               for trial, row in measures["full"].items()
               if row[MEASURE]["total"] != row[MEASURE]["old_marker_total"]}
    missing = [row for row in audits if not row["marker"]]
    if changed != expected or len(missing) != 8 or any(row["distinct_lifetime_connects"] for row in missing):
        raise ValueError(f"stage acceptance differs: {changed}, {missing}")
    contrasts = {mode: summarize(trials, values, {MEASURE: None}) for mode, values in measures.items()}
    return dict(schema=STAGE_SCHEMA, release_sha256=RELEASE_PIN, operator_receipt_sha256=OPERATOR_PIN,
                stage_window="scientific-start-to-verified-kernel-exit",
                bound="If stage entry is unverified, the same worker's executable lifetime contains any possible scientific window.",
                native_audit_sha256=audit_pin, measurements=measures, contrasts=contrasts, independent_ranks=audits,
                previous_contrasts={k: [row for row in values if row["measurement"] ==
                                        "worker_exit_proxy_connects_with_transfer"]
                                    for k, values in old["contrasts"].items()},
                changes=changed, pinned_sources=inputs.used)


def audit_stage(inputs: Evidence, cases: dict, members: dict, audit_rows: list,
                measures: dict, trial: str) -> list:
    """Independently join the published marker and native operations, without the bounds scorer."""
    calls = {call["call_id"]: call for call in cases["calls"]}
    folders = {job["job_id"]: calls[job["terminal_call"]]["source"] for job in cases["jobs"]}
    by_host = defaultdict(list)
    for row in audit_rows:
        by_host[row["host"]].append(row)
    results = []
    for rows in by_host.values():
        reference = rows[0]
        archive = reference["archive"]
        receipt = load(inputs.root / (archive.removesuffix(".tar.gz") + ".json"), reference["receipt_sha256"])
        data, _ = _verified_members(inputs.root / archive, receipt, trial.removeprefix("ambit-").removesuffix("/agent"))
        pids = {r["process"]["pid"] for r in rows}
        connects, c_clean = decode_channel(data, "network-connect", pids, receipt)
        transfers, t_clean = decode_channel(data, "network-transfer", pids, receipt)
        if not c_clean:
            raise ValueError(f"independent complete lifetime inventory absent in {archive}")
        for row in rows:
            worker = row["process"]
            unit = worker["unit"]
            address = folders[worker["job"]] + f"work/science-begin-{worker['rank']}.json"
            marker = json.loads(members[address]) if address in members else None
            if marker:
                begin = marker["process_begin"]
                if (marker["job_id"], marker["rank"], marker["step_id"], begin["host"], begin["boot_id"],
                    begin["pid"]) != (worker["job"], worker["rank"], "0", worker["host"], worker["boot"], worker["pid"]):
                    raise ValueError(f"marker identity differs for {unit}")
                start = begin["observed_boottime_ns"]
                if not worker["exec_boot_ns"] <= start < worker["exit_boot_ns"]:
                    raise ValueError(f"marker outside lifetime {unit}")
                scoped, positive = observed_connections(dict(worker, exec_boot_ns=start), connects, transfers)
                lower = len({connection_key(op) for op in positive})
                upper = lower if t_clean else len(scoped)
            else:
                scoped, positive = row["connects"], row["positive"]
                lower, upper = 0, len(positive) if t_clean else len(scoped)
            for mode, bounds in (("full", [lower, upper]), ("transfer-withheld", [0, len(scoped)]),
                                 ("connect-withheld", [0, None])):
                actual = measures[mode][trial][MEASURE]["rank_answers"][unit]
                if bounds != [actual["lower"], actual["upper"]]:
                    raise ValueError(f"independent {mode} audit differs for {trial} {unit}: {bounds} != {actual}")
                if mode == "full" and bool(marker) != (actual["stage_entry"] == "verified"):
                    raise ValueError(f"stage witness differs for {unit}")
            results.append(dict(trial=trial, unit=unit, marker=address if marker else None, archive=archive,
                                archive_sha256=row["archive_sha256"], connect_sha256=row["connect_stream_sha256"],
                                transfer_sha256=row["transfer_stream_sha256"], bounds=[lower, upper],
                                distinct_lifetime_connects=len(row["connects"]),
                                candidate_connects=scoped, positive_witnesses=positive))
    if {r["unit"] for r in results} != set(measures["full"][trial][MEASURE]["rank_answers"]):
        raise ValueError(f"independent audit denominator differs for {trial}")
    return results


def paper_table(data: dict) -> bytes:
    def show(value) -> str:
        return "unresolved" if value is None else str(value)

    if "pairs" in data:
        lines = ["| Arm | Pair | Observer | Observed order | Slurm job | Step elapsed (ns) | Status |",
                 "|---|---:|---|---:|---|---:|---|"]
        lines.extend(f"| {r['id']} | {r['pair']} | {r['mode']} | {show(r.get('observed_order'))} | {show(r.get('job'))} | "
                     f"{show(r['elapsed_ns'])} | {r['status']} |" for r in data["arms"])
        lines += ["", "| Pair | Valid | ON (ns) | OFF (ns) | ON − OFF (ns) | ON − OFF (% of OFF) |",
                  "|---|---|---:|---:|---:|---:|"]
        lines.extend(f"| {r['pair']} | {r['valid']} | {show(r['on_ns'])} | {show(r['off_ns'])} | "
                     f"{show(r['difference_ns'])} | {show(r['percent'])} |"
                     for r in data["pairs"])
    else:
        stage = data["schema"] == STAGE_SCHEMA
        measurement = MEASURE if stage else "accepted_solve_iterations"
        unit = "distinct connections" if stage else "iterations"
        assignments = data["measurements"]["full"] if stage else data["measurements"]
        lines = [f"| Assignment | Profile | Science | Previous {unit} | Corrected {unit} |",
                 "|---|---|---|---:|---:|"]
        for trial, measures in sorted(assignments.items()):
            row = measures[measurement]
            lines.append(f"| {trial.split('/')[0].rsplit('-', 1)[-1].upper()} | {row['profile']} | {row['science']} | "
                         f"{show(row['old_marker_total' if stage else 'old_total'])} | {show(row['total'])} |")
    return ("\n".join(lines) + "\n").encode()


def verify_outputs(left: Path, right: Path) -> dict:
    receipt = (left / "receipt.json").read_bytes()
    if receipt != (right / "receipt.json").read_bytes():
        raise ValueError("the two replay receipts differ")
    pins = json.loads(receipt)["products"]
    for location in (left, right):
        if {path.name for path in location.iterdir()} != set(pins) | {"receipt.json"}:
            raise ValueError(f"derived product inventory differs in {location}")
        for name, pin in pins.items():
            if digest((location / name).read_bytes()) != pin:
                raise ValueError(f"derived product hash differs: {location / name}")
    return pins


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("study_stage_proxy", "study_heat_iterations", "study_observer_overhead"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--arm-receipts", type=Path)
    parser.add_argument("--arm-pin")
    args = parser.parse_args()
    if args.compare:
        print(json.dumps(verify_outputs(args.output, args.compare), sort_keys=True))
        return
    release = load(RELEASE, RELEASE_PIN)
    if args.component == "study_stage_proxy":
        data = stage_replay(release)
    elif args.component == "study_heat_iterations":
        from scripts.prepare_isc_heat_iterations_v01 import heat_replay
        data = heat_replay(release)
    else:
        from src.ambit.study_observer_overhead import analyze
        design_path = Path("docs/ambit/isc_observer_overhead_v1.json")
        raw_design = design_path.read_bytes()
        design = json.loads(raw_design)
        for name, pin in design["reference_pins"].items():
            load(name, pin)
        if bool(args.arm_receipts) != bool(args.arm_pin):
            raise ValueError("sealed arm receipt and its pin are both required")
        receipt = load(args.arm_receipts, args.arm_pin) if args.arm_receipts else {"arms": []}
        design_pin = digest(raw_design)
        if args.arm_receipts and receipt["design_sha256"] != design_pin:
            raise ValueError("arm receipts belong to a different design")
        data = analyze(design, receipt["arms"])
        data.update(design_sha256=design_pin, arm_receipts_sha256=args.arm_pin)
    raw = encode(data)
    products = {"results.json": raw, "paper-table.md": paper_table(data)}
    if "contrasts" in data:
        products["figure-data.json"] = encode(dict(schema=data["schema"], endpoint=data.get("stage_window",
            "accepted PETSc jobs"), contrasts=data["contrasts"], previous_contrasts=data["previous_contrasts"]))
    reader_paths = [Path(__file__), Path("src/ambit") / (args.component + ".py")]
    if args.component == "study_stage_proxy":
        reader_paths.extend(map(Path, ("src/ambit/study_history_noaa.py", "src/ambit/study_proxy_transfer.py",
                                       "scripts/prepare_isc_operator_verification_v01.py")))
    elif args.component == "study_heat_iterations":
        reader_paths.append(Path("scripts/prepare_isc_heat_iterations_v01.py"))
    with publication(args.output) as root:
        for name, payload in products.items():
            (root / name).write_bytes(payload)
        (root / "receipt.json").write_bytes(encode(dict(
            schema=data["schema"], input_sha256=RELEASE_PIN, reader_sha256={
                str(path.relative_to(Path.cwd()) if path.is_absolute() else path): digest(path.read_bytes())
                for path in reader_paths}, products={name: digest(payload) for name, payload in products.items()})))
    print(json.dumps({"schema": data["schema"], "results_sha256": digest(raw)}, sort_keys=True))


if __name__ == "__main__":
    main()
