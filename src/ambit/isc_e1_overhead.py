"""Run and seal the Stage D paired overhead schedule on the qualified observer."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import time

from .isc_e1_live_plan import HISTORICAL, PREVIOUS_SESSION, S3, STAGE, pin
from .isc_noaa_overhead_arm import TIMER
from .isc_observer_overhead_stage_c import check_window, load_design
from .isc_overhead_expanded import compare
from .study_observer_overhead import BOUNDARY

TEMP = Path("temp")
WORK = TEMP / "isc-e1-overhead"
REVIEW = Path("review/isc27_v4/stage_d/overhead")
WRAPPER = "./deploy/ansible/run_white_lion_ansible.sh"
SEED = "worker-profiles-isc-oh-base"
REFERENCE = TEMP / "ambit-worker-profiles-traj-t001/plan.json"


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def save(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as file:
        json.dump(value, file, indent=2, sort_keys=True)
        file.write("\n")


def trajectory_plan(reference: dict, arm: dict, ordinal: int, scope: str, bounds: list[float]) -> dict:
    plan = dict(reference)
    run = f"ambit-worker-profiles-traj-t{800 + ordinal}"
    plan.update(run_id=run, stage=STAGE, e1_overhead_arm=arm["id"], submission_window_s=bounds)
    plan["assignments"] = [dict(row, id=f"{run}/{row['case']}") for row in reference["assignments"]]
    plan["hosts"] = {**reference["hosts"], "white-lion-login": dict(reference["hosts"]["white-lion-login"], scope=scope)}
    plan["files"] = dict(reference["files"])
    plan["files"]["contract/timed-srun.py"] = TIMER
    key = "src/ambit/trajectory_site.py"
    original = plan["files"][key]
    launcher = "+shlex.join(step)"
    intent = '        save_record(scheduler/"submit-intent.json",dict(argv=submit))'
    if original.count(launcher) != 1 or original.count(intent) != 1:
        raise ValueError("unexpected T001 launch template")
    timed = '+shlex.join(["/usr/bin/python3.10", str(contract/"timed-srun.py"), *step[1:]])'
    guard = ('        start, stop = frozen["submission_window_s"]\n'
             '        if not start <= time.time() < stop:\n'
             '            return dict(state="rejected", error="exclusive window closed before submission")\n')
    plan["files"][key] = original.replace(launcher, timed).replace(intent, guard + intent)
    compile(plan["files"][key], key, "exec")
    return plan


def ordinary_result(root: Path, arm: dict, noaa: dict, hosts: list[str]) -> dict:
    folder = root / "ordinary"
    if "noaa" in arm["id"]:
        ordinary = load(folder / "ordinary.json")
        job = ordinary.get("job")
        timer = ordinary.get("timer") or {}
        ranks = ordinary.get("workers", [])
        expected = {day: "staged" if day in noaa["login_fetch_dates"] else "project" for day in noaa["eight_dates"]}
        sources = {day: route for row in ranks for day, route in row.get("input_sources", {}).items()}
        placement = Counter(row["host"] for row in ranks)
        views = ordinary.get("views", [])
        accounting = [line.split("|") for line in ordinary.get("accounting", {}).get("stdout", "").splitlines()]
        job_ok = any(row[:3] == [job, "COMPLETED", "0:0"] for row in accounting)
        step_ok = any(row[:4] == [f"{job}.0", "COMPLETED", "0:0", "8"] for row in accounting)
        prepared = {row["date"]: row["origin"] for row in ordinary.get("preparation", {}).get("inputs", [])}
        ok = (job_ok and step_ok and sources == expected == ordinary.get("sources")
              and prepared == dict.fromkeys(noaa["login_fetch_dates"], "archive")
              and placement == dict.fromkeys(hosts[1:], 2)
              and len(views) == 8 and {item["rank"] for item in views} == set(range(8))
              and all(item.get("mode") == noaa["worker_archive_policy"] and not item.get("error") for item in views)
              and ordinary.get("science", {}).get("scientific_result") == "pass" and not ordinary.get("error"))
        error = ordinary.get("error")
    else:
        ordinary = load(folder / "ordinary-summary.json")
        jobs = ordinary.get("cases", [])
        timed = list(folder.rglob("scientific-timing.json"))
        timer = load(timed[0]) if len(timed) == 1 else {}
        job = jobs[0].get("job_id") if len(jobs) == 1 else None
        ok = (job is not None and ordinary.get("kind") == "a-inline" and ordinary.get("dispatch_passed") is True
              and jobs[0].get("slurm_state") == "COMPLETED" and jobs[0].get("science") == "pass"
              and jobs[0].get("worker_policy_verified") is True and jobs[0].get("sbatch_rc") == 0)
        error = None
    start, stop = timer.get("start_ns"), timer.get("stop_ns")
    valid_timer = (job is not None and timer.get("job") == job and timer.get("host") in hosts[1:]
                   and timer.get("boundary") == BOUNDARY and timer.get("clock") == "CLOCK_MONOTONIC"
                   and timer.get("rc") == 0 and type(start) is int and type(stop) is int and 0 <= start < stop)
    return dict(job=job, timer=timer, elapsed_ns=stop-start if valid_timer else None,
                verified=bool(ok and valid_timer), reason=error or (None if ok and valid_timer else
                    "fixed route, scientific result, site policy, accounting or step timer did not verify"))


class Schedule:
    def __init__(self, confirmation: dict):
        self.window = confirmation
        self.start, self.end = (datetime.fromisoformat(confirmation[key]) for key in ("start", "end"))
        check_window(confirmation, set(confirmation["hosts"]), self.start)
        self.design = load(REVIEW / "design.json")
        self.hosts = self.design["hosts"]
        if set(self.hosts) != set(confirmation["hosts"]) or self.design["stage"] != STAGE:
            raise ValueError("confirmed hosts or qualified release differ")
        gate = REVIEW.parent / "e1_live_qualification.json"
        if pin(gate) != self.design["e1_live_qualification_sha256"] or not load(gate)["qualified"]:
            raise ValueError("the E1 qualification differs")
        contract, name = (REVIEW.parent / "contract.sha256").read_text().strip().split("  ")
        if pin(Path(name)) != contract:
            raise ValueError("the frozen contract differs")
        self.selection = load(TEMP / S3 / "plan.json")["observer_release"]
        self.manifests = {}
        for host in self.hosts:
            f = TEMP / f"{STAGE}-{host}.json"
            host_pin = self.selection["hosts"][host]
            manifest = load(f)
            if (self.design["host_releases"][host] != host_pin or pin(f) != host_pin["manifest_sha256"]
                    or manifest["release_id"] != host_pin["release"]):
                raise ValueError(f"qualified observer release differs for {host}")
            self.manifests[host] = manifest
        for route in self.design["routes"]:
            if pin(Path(route["reference"])) != route["reference_sha256"]:
                raise ValueError("an overhead workload reference differs")
        self.arms = [arm for route in self.design["routes"] for arm in route["arms"]]
        self.noaa = load_design()
        self.bounds = [self.start.timestamp(), self.end.timestamp()]
        self.scope = self.manifests[self.hosts[0]]["capture_profile"]["filesystem_capture_cgroup"]

    def call(self, play: str, log: Path, values: dict, *, login: bool = False) -> None:
        scope = self.hosts[0] if login else ":".join(self.hosts)
        with log.open("xb") as out:
            result = subprocess.run([WRAPPER, f"deploy/ansible/{play}.yml", "-e", json.dumps(values)],
                                    env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=scope), stdout=out,
                                    stderr=subprocess.STDOUT, check=False)
        if result.returncode:
            raise ValueError(f"{play} exited {result.returncode}. See {log}")

    def preflight(self, label: str, selected: str, log: Path) -> Path:
        identifier = "isc-overhead-preflight-e1-" + label
        self.call("isc_observer_overhead_preflight_v01", log, dict(overhead_preflight_id=identifier))
        path = TEMP / f"{identifier}.json"
        result = load(path)
        by_host = {row["host"]: row for row in result["hosts"]}
        if result["scheduler_snapshot"] or set(by_host) != set(self.hosts):
            raise ValueError("White Lion queue or preflight host scope differs")
        for host, row in by_host.items():
            manifest = load(TEMP / f"{selected}-{host}.json")
            if (row["release"] != [manifest["release_id"]]
                    or row["runtime_sha256"] != manifest["artifacts"]["runtime.pyz"]
                    or row["stack_sha256"] != sha256(manifest["plugstack"].encode()).hexdigest()
                    or row["receiver_present"] or row["owner_present"]
                    or row["policy_stack_sha256"] != self.noaa["deployment_pins"]["/etc/slurm/flexcluster-ambit.plugstack.conf"]):
                raise ValueError(f"{host}: observer OFF state, hook or site policy differs")
        return path

    def activate(self, label: str, predecessor: str, previous_stage: str, log: Path, *, stage: str = STAGE) -> None:
        self.call("slurm_observer_session_activate_v01", log, dict(observer_session_id=f"obs-live-{label}",
            observer_session_stage_id=stage, observer_session_previous_stage_id=previous_stage,
            observer_session_previous_session_id=predecessor, observer_session_hosts=self.hosts,
            observer_session_activate=True))

    def control(self, label: str, action: str, log: Path, *, suffix: str = "", stage: str = STAGE) -> list[dict]:
        self.call("noaa_oisst_observer_control_v01", log, dict(observer_session_id=f"obs-live-{label}",
            observer_session_stage_id=stage, ambit_oisst_run_id=f"ambit-{label}",
            ambit_oisst_observer_action=action, ambit_oisst_receipt_suffix=suffix))
        return [json.loads(load(TEMP / f"ambit-{label}" / f"observer-{action}{suffix}-{host}.json")["stdout"])
                for host in self.hosts]

    def prepare(self) -> None:
        WORK.mkdir(mode=0o700)
        save(WORK / "window.json", self.window)
        for arm in self.arms:
            if (TEMP / arm["id"]).exists():
                raise ValueError(f"refusing arm reuse for {arm['id']}")
        noaa = [dict(arm, case="login-fetch", output=f"temp/{arm['id']}", planned_jobs=1)
                for arm in self.arms if "noaa" in arm["id"]]
        self.noaa.update(arms=noaa, stage=STAGE, scoped_login_cgroup=self.scope, submission_window_s=self.bounds)
        save(WORK / "noaa.json", self.noaa)

    def arm(self, arm: dict, number: int) -> dict:
        root = TEMP / arm["id"]
        root.mkdir(mode=0o700)
        label = f"worker-profiles-isc-oh{number:02}"
        on = arm["mode"] == "ON"
        armed = False
        attempt = dict(arm, verified=False, elapsed_ns=None, reason=None, order_observed=number)
        receipts = {}
        try:
            receipts["before"] = str(self.preflight(f"{number:02}-before", STAGE, root / "preflight-before.log"))
            if on:
                (TEMP / f"ambit-{label}").mkdir(mode=0o700)
                self.activate(label, f"obs-live-{SEED}", STAGE, root / "observer-activate.log")
                armed = True
                before = self.control(label, "check", root / "observer-check.log")
            check_window(self.window, set(self.hosts), datetime.now(self.start.tzinfo))
            if "noaa" in arm["id"]:
                self.call("isc_noaa_overhead_arm_v01", root / "arm.log", dict(overhead_e1=True,
                    overhead_arm_id=arm["id"], overhead_verified_mode=arm["mode"],
                    overhead_design_sha256=pin(WORK / "noaa.json"),
                    overhead_controller_sha256=pin(Path("src/ambit/isc_noaa_overhead_arm.py"))), login=True)
            else:
                plan = root / "plan.json"
                save(plan, trajectory_plan(load(REFERENCE), arm, number - 10, self.scope, self.bounds))
                self.call("isc_e1_lammps_overhead_arm_v01", root / "arm.log",
                          dict(e1_arm=arm["id"], e1_plan_sha256=pin(plan)), login=True)
            attempt.update(ordinary_result(root, arm, self.noaa, self.hosts))
            if on:
                after = self.control(label, "check", root / "observer-postcheck.log", suffix="-post")
                if [row["collectors"] for row in before] != [row["collectors"] for row in after]:
                    raise ValueError("observer collector identities changed during the timed arm")
                receipts["observer_active"] = dict(zip(self.hosts, before, strict=True))
                receipts["observer_postcheck"] = dict(zip(self.hosts, after, strict=True))
        except (OSError, ValueError, KeyError) as error:
            # Retain ordinary timings even when state verification failed.
            try:
                attempt.update(ordinary_result(root, arm, self.noaa, self.hosts))
            except (OSError, ValueError, KeyError):
                pass
            attempt.update(verified=False, reason=str(error))
        finally:
            try:
                if armed:
                    self.control(label, "stop", root / "observer-stop.log")
                receipts["after"] = str(self.preflight(f"{number:02}-after", STAGE, root / "preflight-after.log"))
            except BaseException as error:
                attempt.update(verified=False, reason=f"{attempt['reason'] or ''} Cleanup: {error}".strip())
                raise
            finally:
                attempt["observer_state_receipts"] = receipts
                attempt["files_sha256"] = {str(path): pin(path) for path in sorted(root.rglob("*")) if path.is_file()}
                save(root / "attempt.json", attempt)
        return attempt

    def run(self) -> None:
        self.prepare()
        while datetime.now(self.start.tzinfo) < self.start:
            time.sleep(max(0, min(20, self.start.timestamp() - time.time())))
        check_window(self.window, set(self.hosts), datetime.now(self.start.tzinfo))
        self.preflight("original", HISTORICAL, WORK / "preflight-original.log")
        seed = TEMP / f"ambit-{SEED}"
        seed.mkdir(mode=0o700)
        save(seed / "plan.json", dict(run_id=f"ambit-{SEED}", observer_release=self.selection))
        self.activate(SEED, PREVIOUS_SESSION, HISTORICAL, WORK / "seed-activate.log")
        attempts = []
        error = None
        try:
            self.control(SEED, "stop", WORK / "seed-stop.log")
            for number, arm in enumerate(self.arms, 1):
                if self.end.timestamp() - time.time() < 12*60:
                    error = "The window had less than 12 minutes left before the next arm."
                    break
                print(f"Starting {number}/{len(self.arms)}  {arm['route']}  {arm['mode']}", flush=True)
                attempts.append(self.arm(arm, number))
        except BaseException as exc:
            error = str(exc)
            raise
        finally:
            attempts = [load(path) for arm in self.arms if (path := TEMP / arm["id"] / "attempt.json").is_file()]
            try:
                self.call("isc_scenario_stage_c_restore_v01", WORK / "restore.log",
                          dict(campaign_observer_run=f"ambit-{SEED}"))
                restored = str(self.preflight("restored", HISTORICAL, WORK / "preflight-restored.log"))
            except (OSError, ValueError, KeyError) as exc:
                error = f"{error or ''} Observer restoration: {exc}".strip()
                restored = None
            save(WORK / "result.json", dict(attempts=attempts, routes=compare(self.design, attempts),
                 window=self.window, stage=STAGE, error=error, restored=restored))
            if restored is None:
                raise ValueError(error)


def publish() -> None:
    result = load(WORK / "result.json")
    design = load(REVIEW / "design.json")
    if result["routes"] != json.loads(json.dumps(compare(design, result["attempts"]))):
        raise ValueError("overhead results differ from the paired replay")
    jobs = [arm["job"] for arm in result["attempts"] if arm.get("job")]
    if len(jobs) != len(set(jobs)):
        raise ValueError("a Slurm job was reused across overhead arms")
    planned = [arm for route in design["routes"] for arm in route["arms"]]
    by_id = {arm["id"]: arm for arm in result["attempts"]}
    rows = [by_id.get(arm["id"], dict(arm, verified=False, elapsed_ns=None,
           reason=result["error"] or "arm did not start")) for arm in planned]
    stages = sorted(TEMP.glob("campaign-replay-relocation-20261205-001-apply-*.json"))
    relocation = {row["host"]: dict(available_before=row["available_before"],
        available_after=row["available_after"], replays_relocated=len(row["moved"]), vault=row["destination"])
        for path in stages for row in (load(path),)}
    products = dict(result, arms=rows, preflight_relocation=relocation)
    window = result["window"]
    lines = ["# Stage D observer overhead", "",
             f"The exclusive window was {window['start']} to {window['end']}, Europe/Berlin. "
             f"Both modes used the passive hook from `{STAGE}`. ON arms also ran the native observer. "
             "Times are foreground scientific-step wall times including launch.", "",
             "| Route | Pair | Order | ON (s) | OFF (s) | Slowdown (%) |",
             "| --- | ---: | --- | ---: | ---: | ---: |"]

    def seconds(ns: int | None) -> str:
        return f"{ns / 1e9:.6f}" if ns is not None else "—"

    for route in result["routes"]:
        for pair in route["pairs"]:
            pct = "—" if pair["slowdown_percent"] is None else f"{pair['slowdown_percent']:+.3f}"
            lines.append(f"| {route['route']} | {pair['pair']} | {' → '.join(pair['order'])} | "
                         f"{seconds(pair['on_ns'])} | {seconds(pair['off_ns'])} | {pct} |")
    for route in result["routes"]:
        values = [pair["slowdown_percent"] for pair in route["pairs"] if pair["valid"]]
        lines.append("")
        if values:
            lines.append(f"{route['route']} had {len(values)}/{len(route['pairs'])} valid pairs. "
                         f"Mean slowdown was {route['mean_percent']:+.3f}%, with an observed range of "
                         f"{min(values):+.3f}% to {max(values):+.3f}%.")
        else:
            lines.append(f"{route['route']} had no valid pairs. Mean slowdown and range are unavailable.")
    failed = [arm for arm in rows if not arm["verified"]]
    if failed:
        lines.extend(("", "## Invalid or unstarted arms", ""))
        for arm in failed:
            lines.append(f"- `{arm['id']}` ({arm['mode']}) measured {seconds(arm['elapsed_ns'])} s. {arm['reason']}")
    if result["error"]:
        lines.extend(("", result["error"]))
    if relocation:
        lines.extend(("", "The first setup stopped at the storage check before dispatch. The retry followed "
                      "verified relocation of finalized replay caches on nodes 4 and 6."))
    lines.extend(("", "All five previous hooks were restored." if result["restored"] else
                  "The final observer restoration did not verify.", ""))
    paths = sorted(WORK.glob("*.json"))
    paths.extend(stages)
    paths.extend(sorted(TEMP.glob("isc-e1-overhead-attempt-001/*")))
    paths.extend(sorted(TEMP.glob("isc-overhead-preflight-e1-*.json")))
    paths.extend(sorted(TEMP.glob(f"{STAGE}-white-lion-*.json")))
    paths.extend(sorted(TEMP.glob("ambit-worker-profiles-isc-oh*/observer-*.json")))
    paths.extend(sorted(TEMP.glob("obs-live-worker-profiles-isc-oh*-white-lion-*.json")))
    for arm in result["attempts"]:
        for name, expected in arm["files_sha256"].items():
            if pin(Path(name)) != expected:
                raise ValueError(f"overhead input digest differs for {name}")
    contract, name = (REVIEW.parent / "contract.sha256").read_text().strip().split("  ")
    if pin(Path(name)) != contract:
        raise ValueError("the frozen contract differs after overhead")
    if any((REVIEW / name).exists() for name in ("results.json", "summary.md", "receipt.json")):
        raise FileExistsError("overhead outputs already exist")
    save(REVIEW / "results.json", products)
    with (REVIEW / "summary.md").open("x", encoding="utf-8") as file:
        file.write("\n".join(lines))
    code = [Path("src/ambit") / name for name in
            ("isc_e1_overhead.py", "isc_noaa_overhead_arm.py", "isc_overhead_expanded.py")]
    code.extend(Path("deploy/ansible") / name for name in
                ("isc_e1_lammps_overhead_arm_v01.yml", "isc_noaa_overhead_arm_v01.yml",
                 "noaa_oisst_observer_control_v01.yml", "isc_scenario_stage_c_restore_v01.yml"))
    save(REVIEW / "receipt.json", dict(schema="ambit.isc-e1-overhead-receipt/v1", contract_sha256=contract,
         contract_sha256_unchanged=True, observer_stage=STAGE, input_sha256={str(path): pin(path) for path in paths},
         code_sha256={str(path): pin(path) for path in code},
         output_sha256={path.name: pin(path) for path in sorted(REVIEW.iterdir()) if path.is_file()}))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("window", type=Path, nargs="?")
    cli.add_argument("--validate", action="store_true")
    cli.add_argument("--publish", action="store_true")
    args = cli.parse_args()
    if args.publish:
        publish()
        return
    if args.window is None:
        cli.error("an operator-confirmed window file is required")
    schedule = Schedule(load(args.window))
    if args.validate:
        print(f"Verified {len(schedule.arms)} fixed arms and the qualified release pins")
    else:
        schedule.run()


if __name__ == "__main__":
    main()
