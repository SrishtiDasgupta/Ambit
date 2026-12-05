"""Run Stage P paired macro controls through the Stage D launch and receipt paths."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import time

from .isc_e1_live_plan import HISTORICAL, PREVIOUS_SESSION, STAGE, pin
from .isc_e1_overhead import Schedule, TEMP, REFERENCE, load, ordinary_result, save, trajectory_plan
from .isc_perf_probe import START, STOP, ZONE

WORK = TEMP / "isc-p0-macro"


def stage_name(setting: str) -> str:
    return {"full": STAGE, "core": "obs-stage-isc-p0-core"}[setting]


def arms() -> list[dict]:
    rows = []
    for setting in ("full", "core"):
        for route, label in (("noaa", "NOAA RF914 B/login-fetch"), ("lammps", "LAMMPS T001 A-inline")):
            for pair in range(1, 4):
                order = ("ON", "OFF") if pair % 2 else ("OFF", "ON")
                for ordinal, mode in enumerate(order, 1):
                    rows.append(dict(id=f"ambit-observation-p0-{setting}-{route}-{pair:02}-{ordinal}",
                                     workload=route, route=label, setting=setting, mode=mode, pair=pair, order=ordinal))
    return rows


def selection(schedule: Schedule, stage: str) -> dict:
    by_host = {}
    for host in schedule.hosts:
        original = schedule.selection["hosts"][host]
        manifest = TEMP / f"{stage}-{host}.json"
        candidate = load(manifest)
        previous = schedule.manifests[host]
        if (any(candidate["artifacts"][role] != sha for role, sha in previous["artifacts"].items() if role != "runtime.pyz")
                or candidate["capture_profile"].get("source_selection") !=
                (None if stage == STAGE else "benchmark-attribution-core-v1")):
            raise ValueError(f"{host} baseline profiles or native artifacts differ")
        by_host[host] = dict(original, release=candidate["release_id"], manifest_sha256=pin(manifest))
    return dict(schedule.selection, stage=stage, hosts=by_host, artifacts={"runtime.pyz": candidate["artifacts"]["runtime.pyz"]})


def run() -> None:
    if not START <= time.time() < STOP-1200:
        raise TimeoutError("outside Stage P window")
    hosts = load(Path("review/isc27_v4/stage_d/overhead/design.json"))["hosts"]
    window = dict(hosts=hosts, operator_confirmed=True, authority="Stage P approved window; empty queue checked per arm",
                  start=datetime.fromtimestamp(START, ZONE).isoformat(), end=datetime.fromtimestamp(STOP, ZONE).isoformat())
    runner = Schedule(window)
    WORK.mkdir(mode=0o700)
    schedule = arms()
    runner.noaa.update(arms=[dict(row, observer_stage=stage_name(row["setting"]), case="login-fetch",
                                  planned_jobs=1, output=str(TEMP / row["id"]))
                             for row in schedule if row["workload"] == "noaa"],
                       stage=STAGE, scoped_login_cgroup=runner.scope, submission_window_s=runner.bounds)
    save(WORK / "noaa.json", runner.noaa)
    save(WORK / "schedule.json", dict(window=window, arms=schedule))
    for setting in ("full", "core"):
        stage = stage_name(setting)
        seed = f"worker-profiles-isc-p0{setting[0]}-base"
        seed_folder = TEMP / ("ambit-" + seed)
        seed_folder.mkdir(mode=0o700)
        save(seed_folder / "plan.json", dict(run_id="ambit-"+seed, observer_release=selection(runner, stage)))
        runner.preflight("p0-"+setting+"-orig", HISTORICAL, seed_folder / "original.log")
        runner.activate(seed, PREVIOUS_SESSION, HISTORICAL, seed_folder / "activate.log", stage=stage)
        try:
            runner.control(seed, "stop", seed_folder / "stop.log", stage=stage)
            for number, row in enumerate(schedule, 1):
                if row["setting"] != setting:
                    continue
                if time.time() >= STOP-720:
                    raise TimeoutError("insufficient window for another arm")
                root = TEMP / row["id"]
                root.mkdir(mode=0o700)
                label = f"worker-profiles-isc-p0{number:02}"
                observation = TEMP / ("ambit-" + label)
                receipts = {}
                result = dict(row, verified=False, job=None, elapsed_ns=None, reason=None)
                on = row["mode"] == "ON"
                active = False
                print(f"{number}/24 {row['id']} {row['mode']}", flush=True)
                try:
                    receipts["before"] = str(runner.preflight(f"p0-{number}-pre", stage, root / "preflight.log"))
                    if on:
                        observation.mkdir(mode=0o700)
                        runner.activate(label, "obs-live-"+seed, stage, root / "activate.log", stage=stage)
                        active = True
                        checks = runner.control(label, "check", root / "check.log", stage=stage)
                        required = {"filesystem", "process", "success", "network-connect"}
                        if setting == "full":
                            required.update(("network-dns", "network-transfer"))
                        if any(set(check["collectors"]) != required for check in checks):
                            raise ValueError("unexpected live collector inventory")
                        receipts["live"] = dict(zip(hosts, checks, strict=True))
                        runner.call("isc_perf_snapshot_v01", root / "metrics-start.log",
                                    dict(perf_session=label, perf_snapshot="before", perf_arm=row["id"]))
                    if row["workload"] == "noaa":
                        runner.call("isc_noaa_overhead_arm_v01", root / "arm.log", dict(overhead_p0=True,
                                    overhead_arm_id=row["id"], overhead_verified_mode=row["mode"],
                                    overhead_design_sha256=pin(WORK / "noaa.json"),
                                    overhead_controller_sha256=pin(Path("src/ambit/isc_noaa_overhead_arm.py"))), login=True)
                    else:
                        offset = 40 + (number - (6 if setting == "full" else 12))
                        plan = root / "plan.json"
                        workload = trajectory_plan(load(REFERENCE), row, offset, runner.scope, runner.bounds)
                        save(plan, dict(workload, stage=stage))
                        runner.call("isc_e1_lammps_overhead_arm_v01", root / "arm.log",
                                    dict(e1_arm=row["id"], e1_plan_sha256=pin(plan)), login=True)
                    result.update(ordinary_result(root, row, runner.noaa, hosts))
                    if on:
                        runner.call("isc_perf_snapshot_v01", root / "metrics-end.log",
                                    dict(perf_session=label, perf_snapshot="after", perf_arm=row["id"]))
                        after = runner.control(label, "check", root / "post.log", suffix="-post", stage=stage)
                        if [item["collectors"] for item in checks] != [item["collectors"] for item in after]:
                            raise ValueError("collector identity changed")
                        receipts["postcheck"] = dict(zip(hosts, after, strict=True))
                except (OSError, ValueError, KeyError) as error:
                    if (root / "ordinary").is_dir():
                        try:
                            result.update(ordinary_result(root, row, runner.noaa, hosts))
                        except (OSError, ValueError, KeyError):
                            pass
                    result.update(verified=False, reason=str(error))
                finally:
                    try:
                        if active:
                            runner.control(label, "stop", root / "stop.log", stage=stage)
                            runner.call("slurm_observer_session_audit_v01", root / "audit.log",
                                        dict(observer_audit_session_id="obs-live-" + label, observer_audit_stage_id=stage,
                                             observer_audit_id="obs-audit-" + label, observer_audit_hosts=hosts))
                            receipts["native_audits"] = {host: str(TEMP / f"obs-audit-{label}-{host}.json")
                                                         for host in hosts}
                        receipts["after"] = str(runner.preflight(f"p0-{number}-post", stage, root / "preflight-after.log"))
                    except BaseException as error:
                        result.update(verified=False, reason=f"{result['reason'] or ''} Cleanup failed: {error}".strip())
                        raise
                    finally:
                        save(root / "attempt.json", dict(result, receipts=receipts,
                             files_sha256={str(p): pin(p) for p in sorted(root.rglob("*")) if p.is_file()}))
        finally:
            runner.call("isc_scenario_stage_c_restore_v01", seed_folder / "restore.log",
                        dict(campaign_observer_run="ambit-"+seed))
            runner.preflight("p0-"+setting+"-rest", HISTORICAL, seed_folder / "restored.log")


if __name__ == "__main__":
    run()
