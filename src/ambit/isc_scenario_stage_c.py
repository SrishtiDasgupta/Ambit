"""Replay the frozen ISC Stage C scenario questions from sealed inputs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import re

from .isc_scenario_stage_b import (
    digest, evidence_excerpts, json_bytes, locator, native_rows, read, run_rows, s2_units, unit,
)
from .isc_view_first_test import VIEWS, capture_refs, login_matches, mask
from .schemas.process_sensor_records import ExitEvent, ForkEvent
from .study_history_noaa import file_records, life_sources
from .worker_profile_replay import _ancestors, _verified_members

SCHEMA = "ambit.isc27-stage-c/v1"
S4_ROOT = Path("temp/ambit-worker-profiles-isc-s4")
S2B_ROOT = Path("temp/ambit-worker-profiles-isc-s2b")
REVIEW = Path("review/isc27_v4/stage_c")
HOSTS = ("white-lion-login", *(f"white-lion-node{n}" for n in range(4, 8)))


def frozen_contract(inputs: dict[str, str]) -> str:
    pin_path = REVIEW / "contract.sha256"
    expected, filename = pin_path.read_text().strip().split("  ")
    if digest(Path(filename).read_bytes()) != expected:
        raise ValueError("the v3 contract differs from the frozen pin")
    inputs[filename] = expected
    return expected


def capture(root: Path, host: str, inputs: dict) -> tuple[dict, dict, dict]:
    receipt_path = root / "sealed-inputs" / f"{host}.json"
    receipt = read(receipt_path, inputs)
    archive = receipt_path.with_suffix(".tar.gz")
    data, pins = _verified_members(archive, receipt, root.name.removeprefix("ambit-"))
    inputs[str(archive)] = receipt["archive"]["sha256"]
    return data, pins, receipt


def ref(root: Path, pins: dict, member: str, sequence: int) -> dict:
    return dict(capture_refs(root.parent, root.name, HOSTS[0], member, record=sequence),
                source_sha256=pins[member])


def extract_login(root: Path, cases: list[dict], inputs: dict, *, scoped_captures=None,
                  ordinary_root: Path | None = None) -> tuple[dict, dict, list[dict]]:
    source = None if scoped_captures is None else scoped_captures[HOSTS[0]]
    if source is None:
        data, pins, login = capture(root, HOSTS[0], inputs)
    else:
        data, pins = source.members, source.pins

    def evidence(member, ordinal):
        return (ref(root, pins, member, ordinal) if source is None
                else source.evidence(member, record=ordinal))
    boot, _, lifecycle, _ = life_sources(data)
    births, deaths = defaultdict(list), defaultdict(list)
    for record in lifecycle:
        if isinstance(record.event, ForkEvent):
            births[record.event.child_pid].append(record)
        elif isinstance(record.event, ExitEvent):
            deaths[record.event.pid].append(record.common.boot_ns)
    files = file_records(data)
    health, releases = {}, {}
    if scoped_captures is None:
        plan = read(root / "plan.json", inputs)
        for host in HOSTS:
            receipt = login if host == HOSTS[0] else read(root / "sealed-inputs" / f"{host}.json", inputs)
            if host != HOSTS[0]:
                archive = root / "sealed-inputs" / f"{host}.tar.gz"
                archive_sha256 = digest(archive.read_bytes())
                if archive_sha256 != receipt["archive"]["sha256"]:
                    raise ValueError(f"{host} sealed export differs from its receipt")
                inputs[str(archive)] = archive_sha256
            restoration = read(root / f"observer-restored-{host}.json", inputs)
            if restoration["final"]["release"] != plan["observer_release"]["hosts"][host]["previous_release"]:
                raise ValueError(f"{host} observer predecessor differs")
            health[host] = {channel: row["status"]
                            for channel, row in receipt["replay"]["native_source_audit"]["sources"].items()}
            releases[host] = receipt["audit"]["release_id"]
    else:
        health = {host: {channel: row["status"] for channel, row in capture.health.items()}
                  for host, capture in scoped_captures.items()}
    native = []
    for case in cases:
        trial = case.get("download")
        if not trial or trial["error"]:
            continue
        lo, hi = trial["begin"]["boot_ns"], trial["end"]["boot_ns"]
        pid = trial["begin"]["pid"]
        directory = (root / "ordinary" if ordinary_root is None else ordinary_root) / case["case"]
        origin = read(directory / "download-process.json", inputs)
        if (boot["boot_id"] != trial["begin"]["boot_id"] or origin["boot_id"] != boot["boot_id"]
                or origin["pid"] != pid or trial["end"]["pid"] != pid):
            raise ValueError("S4 boot or process identity differs")
        ancestors = _ancestors(pid, lo, births, deaths)
        chain = []
        for child, born, _ in ancestors:
            for record in births[child]:
                if record.common.boot_ns == born:
                    chain.append({
                        "ref": evidence("process/events.jsonl", record.common.sequence),
                        "decoded": {"boot_ns": born, "child_pid": child, "parent_pid": record.event.parent_pid},
                    })
        paths = {row["path"].encode() for row in trial["files"]}
        for number, opened in files:
            if (opened.tgid == pid and opened.result >= 0 and opened.flags & 64
                    and lo <= opened.entry_boot_ns <= opened.exit_boot_ns <= hi
                    and (opened.input_path in paths or opened.resolved_path in paths)):
                native.append({
                    "kind": "login", "host": "login", "run_id": case["run_id"],
                    "started": opened.entry_boot_ns, "pid": pid, "operation": "staged archive file create",
                    "outcome": "success", "path": opened.input_path.decode(errors="backslashreplace"),
                    "device": [opened.device_major, opened.device_minor], "inode": opened.inode,
                    "mount_id": opened.mount_id, "boot_id": boot["boot_id"],
                    "entry_ns": opened.entry_boot_ns, "exit_ns": opened.exit_boot_ns,
                    "flags": opened.flags, "result": opened.result,
                    "ancestors": [fork["decoded"]["parent_pid"] for fork in chain],
                    "evidence": evidence("filesystem/filesystem.raw", number), "chain": chain,
                })
    return health, releases, native


def s4_units(view: str, case: dict, directory: Path, login: list[dict], clean_process: bool) -> list[dict]:
    calls = case["calls"]
    job = case.get("job_id")
    truth_path = locator(directory / "result.json")
    records = [{
        "kind": "call", "host": "login", "id": index, "dispatch": c["dispatch"]["boot_ns"],
        "returned": c["return"]["boot_ns"], "executor_pid": c["dispatch"]["pid"],
        "result": c["tool_result"]["stdout"],
    } for index, c in enumerate(calls)]
    if not case.get("download") or case["download"]["error"]:
        return [unit(str(index), None, None, "unknown", [], [truth_path],
                     reason="The fixed download did not produce the expected independent receipt.")
                for index in range(len(calls))]
    projected = mask([*records, *login], view)
    operations = [row for row in projected if row["kind"] == "login"]
    returned = records[-1]["result"]
    observed_job = (job if view in {"V1", "V4", "AMBIT"} and job
                    and re.fullmatch(rf"{job}(?:;[^\s;]+)?\s*", returned) else None)
    accounting_rows = [line.split("|") for line in case.get("accounting", {}).get("stdout", "").splitlines()]
    allocation = next((dict(state=fields[1], nodes=fields[4])
                       for fields in accounting_rows if len(fields) == 5 and fields[0] == job), None)
    if view == "V4":
        ownership = {c["id"] for c in records for row in operations if login_matches(c, row)}
    elif view == "AMBIT":
        origin = records[0]
        ownership = {
            0 for row in operations
            if len(row["chain"]) >= 2 and origin["executor_pid"] in row["ancestors"]
            and any(fork["decoded"]["parent_pid"] == origin["executor_pid"]
                    and origin["dispatch"] <= fork["decoded"]["boot_ns"] <= origin["returned"]
                    for fork in row["chain"])
        }
    else:
        ownership = set()
    resolved = bool(ownership) and (view != "AMBIT" or clean_process)
    out = []
    for index in range(len(calls)):
        expected = {"download": index == 0, "job": job if index == 1 else None}
        known_job = observed_job if index == 1 else None
        observed = {"download": index in ownership, "job": known_job} if resolved else None
        if index == 1 and allocation:
            expected["allocation"] = allocation
            if observed is not None:
                observed["allocation"] = allocation if known_job else None
        evidence = [locator(directory / ("download-tool-call.json" if index == 0 else "submit-tool-call.json"))]
        if view in {"V4", "AMBIT"}:
            evidence.extend(row["evidence"] for row in operations)
            if view == "AMBIT":
                evidence.extend(fork["ref"] for row in operations for fork in row["chain"])
        answer = unit(str(index), expected, observed, "resolved" if resolved else "unknown",
                      evidence, [truth_path, locator(directory / "download-result.json")])
        answer["independently_returned_job"] = known_job
        if view == "V4":
            answer["per_call_executor_reading"] = {"download": None, "job": known_job, "score": "unknown"}
        out.append(answer)
    return out


def s2b_results(root: Path, inputs: dict) -> tuple[list[dict], list[dict], list[dict]]:
    report = root / "ordinary/controller-result.json"
    if not report.is_file():
        return [dict(scenario="S2b", run_id=f"{root.name}/s2b-{index:02}", job_ids=[],
                     stale_node=HOSTS[1 + (index - 1) % 4], attempted=False, scientific_verdict=None,
                     blocker="Verified dated historical forcing copy pending") for index in range(1, 6)], [], []
    cases = read(report, inputs)["cases"]
    records, health, raw = native_rows(root, cases, "s2", inputs)
    runs = [dict(row, scenario="S2b", attempted=True) for row in run_rows("s2", root, health, cases)]
    for row, case in zip(runs, cases, strict=True):
        row["forcing_errors"] = case.get("forcing_errors", {})
    answers = []
    for case in cases:
        directory = root / "ordinary" / case["case"]
        jobs = {case["staging"]["job_id"], case.get("members_job", {}).get("job_id")}
        for view in VIEWS:
            projected = mask([record for record in records if record["job"] in jobs], view)
            units = s2_units(view, case, directory, projected, health) if "placement" in case else []
            score = next((s for s in ("wrong", "unknown", "correct") if any(u["score"] == s for u in units)),
                         "not_applicable")
            limits = [f"{host} {source} {status}" for host, names in health.items()
                      for source, status in names.items() if status != "clean"]
            answers.append(dict(scenario="S2b", run_id=case["run_id"], question="Q1", view=view,
                                score=score, label=score if score in {"unknown", "not_applicable"} else "resolved",
                                units=units, value=[u["value"] for u in units], coverage_limits=limits,
                                evidence=[ref for u in units for ref in u["evidence"]],
                                telemetry="not emulated" if view in {"V1", "V2", "V4"} else None))
    return runs, answers, evidence_excerpts(answers, records, {"S2b": raw})


def summary(runs: list[dict], answers: list[dict], counts: dict) -> str:
    out = ["# ISC Stage C", "", "Each table entry is correct / wrong / unknown.", "",
           "| Scenario | Question | V1 | V2 | V3 | V4 | AMBIT | Independent truth |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for scenario, question, truth in (("S2b", "Q1", "Pre-run digests and member placement"),
                                     ("S4", "Q3", "Fixed controller timestamps and Slurm accounting")):
        if not any(row["scenario"] == scenario for row in answers):
            out.append(f"| {scenario} | {question} | — | — | — | — | — | No allocated runs |")
            continue
        fields = [" / ".join(str(counts[scenario][view][s]) for s in ("correct", "wrong", "unknown")) for view in VIEWS]
        out.append(f"| {scenario} | {question} | {' | '.join(fields)} | {truth} |")
    out.extend(("", "## S4 detached login work", ""))
    s4 = [r for r in runs if r["scenario"] == "S4"]
    passes = sum(r["scientific_verdict"] == "pass" for r in s4)
    out.append(f"The independent NOAA checker passed {passes} of {len(s4)} assigned runs.")
    if counts["S4"]["V4"]["wrong"] == 10 and counts["S4"]["AMBIT"]["correct"] == 10:
        out.append("Both v3 expectations held. V4 attributed the detached download to the next call under J2. "
                   "That produced two wrong call answers per run. AMBIT recovered the originating call using "
                   "the observed fork chain and file creates. The strict per-call-executor reading leaves the "
                   "download's call attribution unknown.")
    else:
        out.append("One or more of the frozen S4 expectations did not hold across every assigned run. "
                   "The table and per-call answer rows retain each outcome.")
    sufficient = [(r["run_id"], u["unit"]) for r in answers if r["view"] == "V4" for u in r["units"]
                  if u["score"] == "correct"]
    if sufficient:
        out.append("V4 answered these units correctly. " + ", ".join(f"{run}/{unit}" for run, unit in sufficient) + ".")
    out.extend(("", "## S2b historical forcing", ""))
    s2b = [r for r in runs if r["scenario"] == "S2b"]
    if not any(row["attempted"] for row in s2b):
        out.append("The five fixed slots remain unstarted pending verification of an older station copy with a missing evaluation tail. "
                   "The frozen Stage B results cover the prior S2 configuration.")
    else:
        member_results = [row for row in s2b if row.get("scientific_verdict")]
        expected_failures = sum(
            sum(not verdict["passed"] for verdict in row["scientific_verdict"].get("members", {}).values()) == 1
            and len(row.get("forcing_errors", {})) == 1 for row in member_results
        )
        out.append(f"The checker found one failing member with an explicit forcing error in {expected_failures} of "
                   f"{len(s2b)} assigned runs. Per-member verdicts appear in the run inventory.")
    out.extend(("", "## Other deliverables", "",
                "The [RF914 overhead report](overhead/summary.md) lists the paired arms and available timing. "
                "The [E1 design](e1_design.md) gives the sensor and scheduler changes, qualification work and estimate.", ""))
    return "\n".join(out)


def replay(destination: Path, root: Path = S4_ROOT) -> None:
    inputs: dict[str, str] = {}
    pin = frozen_contract(inputs)
    cases = read(root / "ordinary/controller-result.json", inputs)["cases"]
    health, releases, native = extract_login(root, cases, inputs)
    plan = read(root / "ordinary/fixed-plan.json", inputs)
    by_case = {row["case"]: row for row in cases}
    runs, answers, excerpts = s2b_results(S2B_ROOT, inputs)
    for name in plan["cases"]:
        case = by_case.get(name, {})
        run_id = f"{root.name}/{name}"
        runs.append(dict(scenario="S4", run_id=run_id, job_ids=[case["job_id"]] if "job_id" in case else [],
                         scientific_verdict=case.get("science", {}).get("scientific_result"),
                         nodes=case.get("science", {}).get("hosts", []),
                         attempted=bool(case), error=case.get("error"), observer_release=releases,
                         coverage_health=health))
        if not case:
            continue
        records = [row for row in native if row["run_id"] == run_id]
        native_by_ref = []
        for record in records:
            native_by_ref.append(dict(record["evidence"], decoded={
                k: v for k, v in record.items() if k not in {"evidence", "chain"}
            }))
            native_by_ref.extend(dict(fork["ref"], decoded=fork["decoded"]) for fork in record["chain"])
        for view in VIEWS:
            units = s4_units(view, case, root / "ordinary" / name, records, health[HOSTS[0]]["process"] == "clean")
            limits = [f"{host} {source} {status}" for host, names in health.items()
                      for source, status in names.items() if status != "clean"]
            score = next((s for s in ("wrong", "unknown", "correct") if any(u["score"] == s for u in units)), "unknown")
            answers.append(dict(scenario="S4", run_id=run_id, question="Q3", view=view, score=score,
                                label="unknown" if score == "unknown" else "resolved", units=units,
                                value=[u["value"] for u in units], coverage_limits=limits,
                                evidence=[ref for u in units for ref in u["evidence"]],
                                telemetry="not emulated" if view in {"V1", "V2", "V4"} else None))
            for u in units:
                if u["score"] in {"correct", "wrong"}:
                    included = [n for n in native_by_ref if any(
                        n["file"] == e["file"] and n["record"] == e.get("record") and n["member"] == e.get("member")
                        for e in u["evidence"])]
                    excerpts.append(dict(run_id=run_id, scenario="S4", question="Q3", view=view, unit=u["unit"],
                                         score=u["score"], evidence=u["evidence"], native_records=included,
                                         truth_evidence=u["truth_evidence"]))
    counts = {scenario: {view: Counter(u["score"] for r in answers
        if r["view"] == view and r["scenario"] == scenario for u in r["units"]) for view in VIEWS}
        for scenario in ("S2b", "S4")}
    for ordinary in sorted((root / "ordinary").rglob("*")):
        if ordinary.is_file():
            inputs[str(ordinary)] = digest(ordinary.read_bytes())
    products = {
        "runs.json": json_bytes(dict(schema=SCHEMA, rows=runs)),
        "answers.json": json_bytes(dict(schema=SCHEMA, rows=answers, counts=counts)),
        "evidence_excerpts.json": json_bytes(dict(schema=SCHEMA, rows=excerpts)),
        "summary.md": summary(runs, answers, counts).encode(),
    }
    destination.mkdir(parents=True, exist_ok=False)
    for filename, payload in products.items():
        (destination / filename).write_bytes(payload)
    (destination / "receipt.json").write_bytes(json_bytes(dict(schema=SCHEMA, contract_sha256=pin,
        inputs_sha256=inputs, outputs_sha256={filename: digest(data) for filename, data in products.items()})))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    replay(cli.parse_args().destination)
