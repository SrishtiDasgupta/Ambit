"""Run four fixed NOAA E2b ABBA comparisons using the F2.3 worker gate."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from . import isc_e2_campaign as prior
from .isc_e2b_scoped import launch, load, save, verify_arm
from .isc_e2b_stats import block_deltas, inference
from .isc_perf_p3b import steal

HOSTS = tuple(prior.HOSTS[:5])
ATTEMPT = os.environ.get("AMBIT_F23_NOAA_ATTEMPT", "q01")
RUNS = Path("temp/isc-f23-qual/noaa")
WORK = RUNS / (ATTEMPT if ATTEMPT != "q01" else "")
LAYOUT = Path("temp/isc-f23-noaa")
STAGE = f"/var/tmp/isc-f23-noaa-{ATTEMPT}"
GATE_TAG = f"f23n{ATTEMPT[1:]}"
LIMIT = ("head:login:compute",)
PLAY = Path("deploy/ansible/isc_e2b_scoped.yml")
RESERVATION = Path("deploy/ansible/isc_f23_noaa_reservation.yml")
GATE = Path("deploy/ansible/isc_f23_prolog_config.yml")
CANDIDATE = Path("review/isc27_v4/stage_f23/candidate.json")
MEASUREMENT = Path("review/isc27_v4/stage_e/e2_overhead/sizing/workload-members.sha256.json")


def schedule(attempt: str) -> list[tuple[int, int, str]]:
    if attempt not in ("q01", "q02", "q03"):
        raise ValueError(f"Unknown NOAA operator attempt {attempt}")
    return [(block, member, mode)
            for block in range(3 if attempt == "q03" else 1, 5)
            for member, mode in enumerate(("off", "default", "default", "off"), 1)]


def verify_resume(initial: dict, checks: dict) -> None:
    earlier = RUNS / "q02"
    records = [load(path) for path in earlier.glob("arms/*/record.json")]
    expected = {(block, member) for block in (1, 2) for member in range(1, 5)}
    if len(records) != len(expected) or {(r["block"], r["member"]) for r in records} != expected:
        raise ValueError("Resume requires all eight original arm receipts")
    layout = load(earlier / "layout-initial.json")
    for host in HOSTS:
        reference = load(earlier / f"{host}-platform.json")
        if (any(checks[host][key] != reference[key] for key in
                ("boot_id", "kernel", "btf_sha256", "packages_sha256", "artifacts", "cpus"))
                or initial["hosts"][host]["hostId"] != layout["hosts"][host]["hostId"]):
            raise ValueError(f"{host}: original comparison platform changed")


def run_arm(block: int, slot_number: int, mode: str, checks: dict, manifest: str, release: dict) -> dict:
    suffix = "off" if mode == "off" else "on"
    slot = f"arm-b208-f23-{suffix}-{block}-{slot_number}" + (f"-r{ATTEMPT[-1]}" if ATTEMPT != "q01" else "")
    folder = WORK / "arms" / slot
    folder.mkdir(parents=True)
    layout_before = prior.live_layout(slot + "-before", LAYOUT, expected_hosts=HOSTS)
    spec = dict(slot=slot, block=block, member=slot_number, mode=mode, route="noaa",
                kind="comparison", units=4569000, package_manifest_sha256=manifest, platform_checks=checks)
    args = dict(arm=spec, arm_hosts=HOSTS, stage=STAGE, results=str((WORK/"arms").resolve()))
    save(folder/"intent.json", dict(spec=spec, layout_before=layout_before, candidate_sha256=hashlib.sha256(CANDIDATE.read_bytes()).hexdigest()))
    rc = launch(HOSTS, PLAY, dict(args, action="arm"), folder/"ansible.log")
    receipts, problems = {}, []
    for host in HOSTS:
        path = folder / (host+".json")
        result = load(path) if path.exists() else {}
        if result.get("rc") == 0:
            receipts[host] = json.loads(result["stdout"])
        else:
            problems.append(dict(host=host, issue=result.get("stderr") or "Worker receipt missing"))
    row = dict(spec, ansible_rc=rc, hosts=receipts, layout_before=layout_before)
    try:
        row["layout_after"] = prior.live_layout(slot + "-after", LAYOUT, expected_hosts=HOSTS)
    except (ValueError, RuntimeError) as error:
        problems.append(dict(issue=str(error)))
    if "layout_after" in row:
        for host in HOSTS:
            if row["layout_after"]["hosts"][host]["hostId"] != layout_before["hosts"][host]["hostId"]:
                problems.append(dict(host=host, issue="Nova placement changed during arm"))
    problems.extend(verify_arm(row, HOSTS, f23=release))
    if mode == "default" and not problems:
        save(folder/"operands.json", receipts[HOSTS[0]]["operands"])
        launch(HOSTS, PLAY, dict(args, action="review"), folder/"review.log")
        row["recount"] = {}
        for host in HOSTS:
            path = folder / f"review-{host}.json"
            result = load(path) if path.exists() else {}
            if result.get("rc") == 0:
                row["recount"][host] = json.loads(result["stdout"])
            else:
                problems.append(dict(host=host, issue=result.get("stderr") or "Native review receipt missing"))
    if not problems:
        login = receipts[HOSTS[0]]
        ordinary = login["ordinary"]
        timer = login["timer_fences"]
        wall_ns = ordinary["total_end_ns"] - ordinary["total_begin_ns"]
        row["phase_seconds"] = ordinary["science"]["body_ns"] / 1e9
        row["total_raw_seconds"] = wall_ns / 1e9
        row["total_seconds"] = (wall_ns-timer["before_ns"]-timer["after_ns"]) / 1e9
        row["steal_percent"] = {host: steal(result["before"]["ticks"], result["after"]["ticks"])
                                for host, result in receipts.items()}
        row["max_worker_gate_seconds"] = (max(
            (receipts[host]["allocation_gate"]["finished_ns"]-receipts[host]["allocation_gate"]["started_ns"])/1e9
            for host in HOSTS[1:]) if mode != "off" else None)
    row["diagnostics"] = problems
    save(folder/"record.json", row)
    print(slot, row["ordinary"].get("job"), row.get("phase_seconds"), problems, flush=True)
    return row


def summarize() -> dict:
    rows = [load(path) for path in sorted(WORK.glob("arms/*/record.json"))]
    if ATTEMPT == "q03":
        rows.extend(load(path) for path in sorted((RUNS / "q02").glob("arms/*/record.json")))
    metrics = ("phase_seconds", "total_raw_seconds", "total_seconds")
    blocks = []
    for index in range(1, 5):
        group = sorted((r for r in rows if r["block"] == index), key=lambda r: r["member"])
        row = dict(block=index, arms=[a["slot"] for a in group], complete=len(group)==4 and
                   not any(a["diagnostics"] for a in group))
        if row["complete"]:
            row.update({stat: block_deltas(tuple(arm[stat] for arm in group)) for stat in metrics})
        blocks.append(row)
    baseline = load(Path("review/isc27_v4/stage_g/e2b/results.json"))
    comparisons = [r for r in baseline["comparisons"] if r["route"] == "noaa" and r["profile"] == "default"]
    samples = {stat: [r[stat]["mean_percent"] for r in blocks if r["complete"]] for stat in metrics}
    try:
        estimates = {stat: inference(values) for stat, values in samples.items()}
    except ImportError:
        # Use the same statistics module with the Mac's E2b SciPy install.
        environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        calculate = ("import json,runpy,sys; f=runpy.run_path(sys.argv[1])['inference']; "
                     "print(json.dumps({k:f(v) for k,v in json.load(sys.stdin).items()}))")
        raw = subprocess.check_output(
            ["/usr/bin/python3", "-B", "-c", calculate, str(Path(__file__).with_name("isc_e2b_stats.py"))],
            input=json.dumps(samples), text=True, env=environment)
        estimates = json.loads(raw)
    return dict(blocks=blocks, arms_retained=len(rows), e2b_noaa_default=comparisons,
                comparisons=estimates)


def main() -> None:
    arms = schedule(ATTEMPT)
    if sys.argv[1:] == ["summarize"]:
        print(json.dumps(summarize(), sort_keys=True, indent=2))
        return
    initial = prior.live_layout(f"probe-{time.time_ns()}", LAYOUT, expected_hosts=HOSTS)
    save(WORK/"layout-initial.json", initial)
    release = load(CANDIDATE)
    checks = {host: load(WORK/f"{host}-platform.json") for host in HOSTS}
    if ATTEMPT == "q03":
        verify_resume(initial, checks)
    for host, witness in checks.items():
        expected = dict(release["native_artifacts_by_host"][host], **{"runtime.pyz": release["runtime_sha256"]})
        if (witness["artifacts"] != expected or witness["cpus"] != initial["hosts"][host]["flavor"]["vcpus"]
                or witness["available_bytes"] <= 1073741824):
            raise ValueError(f"{host}: F2.3 platform or reserve preflight failed")
    manifest = hashlib.sha256(MEASUREMENT.read_bytes().rstrip(b"\n")).hexdigest()
    reservation_ok = False
    activated = False
    try:
        if launch(HOSTS[:1], RESERVATION, dict(f23_reservation_action="create"), WORK/"reserve.log") != 0:
            raise RuntimeError("NOAA reservation failed")
        reservation_ok = True
        rc = launch(LIMIT, GATE, dict(f23_tag=GATE_TAG, f23_uid=39200065, f23_watchdog_seconds=55,
                    f23_job_prefix="e2-arm-b208-f23-on-", f23_mode="gate", f23_action="enable"), WORK/"enable.log")
        if rc:
            raise RuntimeError("The NOAA prolog activation failed")
        activated = True
        for index, member, mode in arms:
            arm = run_arm(index, member, mode, checks, manifest, release)
            if not arm["hosts"]:
                raise RuntimeError(f"No operator receipt for {arm['slot']}; inspect the retained attempt")
    finally:
        if activated:
            rc = launch(LIMIT, GATE, dict(f23_tag=GATE_TAG, f23_action="restore"), WORK/"restore.log")
            if rc:
                print("NOAA prolog restoration failed", flush=True)
            else:
                tag = "f23n3restored" if ATTEMPT == "q03" else "f23nrestored"
                launch(LIMIT, GATE, dict(f23_tag=tag, f23_action="inspect"), WORK/"inspect.log")
        if reservation_ok:
            launch(HOSTS[:1], RESERVATION, dict(f23_reservation_action="release"), WORK/"release.log")
    save(WORK/"results.json", summarize())


if __name__ == "__main__":
    main()
