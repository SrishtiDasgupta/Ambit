"""Replay the probe-free NOAA diagnostic without rewriting legacy pinned readers."""

import argparse
import json
from pathlib import Path

from .attributed_journal import ordinary_records
from .common_agent_terminal import save_record
from .common_noaa_submission import terminal_state
from .hermes_revision_replay import login_actions, network_measurement, object_record, ordered_calls, witness
from .hermes_scheduler_revision import MEASURED_EXECUTION
from .hermes_science_replay import _login, trial_cost
from .noaa_campaign_publication import pin
from .noaa_campaign_result import check_job
from .noaa_oisst_worker_profile_replay import _host
from .worker_execution_profiles import WORKER_EXECUTION_PROFILES


def require_fixed_references(references: list[dict], calibration: str) -> None:
    if len(references) != 4 or {r.get("profile") for r in references} != set("ABCD"):
        raise ValueError("measured NOAA model launch requires four fixed A–D qualifications")
    for result in references:
        if (result.get("schema") != "ambit.measured-noaa-diagnostic/v1"
                or result.get("execution_contract") != MEASURED_EXECUTION
                or result.get("calibration", {}).get("id") != calibration):
            raise ValueError("fixed NOAA qualification uses another execution contract or calibration")
        jobs = result.get("cases", {}).get("login-fetch", {}).get("jobs", [])
        if len(jobs) != 1 or jobs[0].get("independent_check", {}).get("passed") is not True:
            raise ValueError("fixed NOAA staged route lacks independent scientific acceptance")


def jobs_in(calls: list[dict], members: dict, profile: str) -> list[dict]:
    jobs = []
    for call in calls:
        if not call.get("job_id"):
            continue
        job, prefix = call["job_id"], call["source"]
        get = lambda name: object_record(members, prefix + name)
        launch, assigned = get("slurm/launch.json"), get("slurm/input-plan.json")
        ranks, = [int(a.split("=", 1)[1]) for a in launch["sbatch"] if a.startswith("--ntasks=")]
        row = dict(job_id=job, profile=profile, rank_count=ranks, launch=launch, workers=[], access_checks=[],
                   terminal_call=call["call_id"], scientific_verdict=get("slurm/scientific-verdict.json"),
                   observations=get("slurm/policy-status.json"))
        accounting = get("slurm/accounting.json")
        row["slurm_state"] = terminal_state(job, accounting) if {"rc", "stdout"} <= accounting.keys() else None
        row["independent_check"] = check_job(row, call, members)
        for rank in range(ranks):
            view, begin, end = [get(f"work/{name}-{rank}.json") for name in ("view", "science-begin", "science-end")]
            host = view.get("host")
            if (view.get("execution_contract") != MEASURED_EXECUTION or not isinstance(view.get("staged"), dict)
                    or "probe" in view or not all(witness(view.get(k), host) for k in ("begin", "end"))):
                continue
            if not (witness(begin.get("process_begin"), host) and witness(end.get("process_end"), host)
                    and all((r.get("job_id"), r.get("step_id"), r.get("rank"), r.get("host")) == (job, "0", rank, host)
                            for r in (view, begin, end))):
                continue
            worker = dict(begin, process_end=end["process_end"])
            if any(assigned.get(day) != source for day, source in worker["input_sources"].items()):
                raise ValueError("scientific input differs from the authored NOAA invocation")
            row["workers"].append(worker)
            row["access_checks"].append(view)
        jobs.append(row)
    return jobs


def report(root: Path) -> dict:
    bundle = json.loads((root / "bundle.json").read_bytes())
    if bundle.get("execution_contract") != MEASURED_EXECUTION or bundle["profile"] not in WORKER_EXECUTION_PROFILES:
        raise ValueError("expected a frozen measured NOAA diagnostic")
    cases = {}
    for kind in bundle["cases"]:
        if not (root / (kind + "-records.tar.gz")).is_file():
            launch_log = root / (kind + "-play.log")
            cases[kind] = dict(state="unresolved_start" if launch_log.is_file() else "no_launch_receipt",
                               ordinary_archive="missing", launch_log_sha256=pin(launch_log) if launch_log.is_file() else None,
                               policy_probe="not_applicable")
            continue
        summary, members = ordinary_records(root, kind)
        calls = ordered_calls(members)
        jobs = jobs_in(calls, members, bundle["profile"])
        hosts = {}
        ranks = []
        for host in sorted(bundle["hosts"].keys() - {"white-lion-login"}):
            if not jobs or not (root / "sealed-inputs" / (host + ".json")).is_file():
                continue
            native = _host(root, root.name.removeprefix("ambit-"), host, jobs, include_attempts=True)
            clean = all(native["health"][s]["status"] == "clean" and
                        native["health"][s]["health"].get("ring_reservation_failures") == 0
                        for s in ("network-connect", "network-transfer"))
            for step in native["cases"]:
                for rank in step["workers"]:
                    rank.pop("policy_probe", None)
                    ranks.append(dict(rank, host=host, job_id=step["job_id"], clean=clean))
            hosts[host] = native
        cost = trial_cost(members)
        counts = network_measurement({j["job_id"]: j["rank_count"] for j in jobs}, ranks, "science_network",
                                     uncertain=bool(cost["unresolved_submissions"]))
        login = _login(root, login_actions(members, calls, kind))
        cases[kind] = dict(jobs=jobs, calls=calls, cost=cost, hosts=hosts, dispatch_passed=summary["dispatch_passed"],
                           login=login, policy_probe="not_applicable", network={"science_network": counts},
                           ordinary_sha256=pin(root / (kind + "-records.tar.gz")))
    return dict(schema="ambit.measured-noaa-diagnostic/v1", run=root.name, execution_contract=MEASURED_EXECUTION,
                calibration=bundle["calibration"], profile=bundle["profile"], purpose=bundle["purpose"],
                cases=cases, bundle_sha256=pin(root / "bundle.json"))


def publish(root: Path, receipt: Path, destination: Path) -> None:
    from .attributed_operations import DEFAULT_SPEC, encode, export, publication
    from .noaa_campaign_publication import detached_analysis

    source = root.parent.resolve()
    replay = json.loads(receipt.read_bytes())
    if json.loads(encode(report(root))) != replay:
        raise ValueError("measured NOAA result changed during replay")
    with publication(destination) as target:
        (target / "qualification.json").write_bytes(encode(replay))
        archives = {case: f"{root.name}/{case}-records.tar.gz" for case in replay["cases"]
                    if "ordinary_sha256" in replay["cases"][case]}
        bundle = f"{root.name}/bundle.json"
        replay_name = receipt.resolve().relative_to(source).as_posix()
        selection = dict(schema="ambit.operation-selection/v1",
            sources={**{name: pin(source / name) for name in (bundle, *archives.values())},
                     replay_name: pin(receipt)}, groups=[
            dict(adapter="noaa-hermes/v1", bundle=bundle, replay=replay_name, archives=archives,
                 group="qualification")])
        (target / "selection.json").write_bytes(encode(selection))
        export(target / "selection.json", source, target / "table", spec_path=DEFAULT_SPEC)
        detached_analysis(source, target, DEFAULT_SPEC)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    save_record(args.output or args.root / "measured-result-v1.json", report(args.root))
