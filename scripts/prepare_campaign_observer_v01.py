"""Freeze off-paper seqpacket controls and A–D preview plans."""

import argparse
import json
from pathlib import Path
import shutil

from src.ambit.attributed_operations import digest
from src.ambit.campaign_observer_release import CANDIDATE_STAGE, selection
from src.ambit.common_agent_terminal import save_record
from src.ambit.noaa_fixed_b_qualification import HISTORICAL, pin
from src.ambit.study_release import assignment_binding
from src.ambit.worker_profile_replay import HOSTS


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def freeze(root: Path, template: str, run: str, purpose: str, cases: set[str] | None = None) -> dict:
    source = root / template
    plan = read(source / "plan.json")
    plan.update(run_id=run, stage=CANDIDATE_STAGE, purpose=purpose)
    plan["qualification_predecessors"] = {host: "obs-live-worker-profiles-traj-t270" for host in HOSTS}
    for host, host_plan in plan["hosts"].items():
        staged = root / f"{CANDIDATE_STAGE}-{host}.json"
        manifest = read(staged)
        host_plan.update(release=manifest["release_id"], manifest_sha256=pin(staged),
                         scope=manifest["capture_profile"]["filesystem_capture_cgroup"])
    if cases is not None:
        plan["assignments"] = [dict(row, id=f"{run}/{row['case']}") for row in plan["assignments"]
                               if row["case"] in cases]
        if {row["case"] for row in plan["assignments"]} != cases:
            raise ValueError("missing fixed control")
        plan.pop("agent_assignment", None)
    else:
        plan["agent_assignment"]["id"] = run + "/agent"
    plan["observer_release"] = selection(root, plan)
    if purpose == "observer-qualification" and "traj-t" in run:
        module = "src/ambit/trajectory_controls.py"
        plan["files"][module] = Path(module).read_text()
        from src.ambit.trajectory_controls import validate_plan
        validate_plan(plan, plan["checker_sha256"])
    target = root / run
    target.mkdir(mode=0o700)
    for host in HOSTS:
        shutil.copyfile(source / f"preflight-{host}.json", target / f"preflight-{host}.json")
    save_record(target / "plan.json", plan)
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry-trajectory", action="store_true")
    args = parser.parse_args()
    root = Path("temp")
    for host in HOSTS:
        live = read(root / f"obs-path-preflight-seqpacket-campaign-001-{host}.json")
        previous = read(root / f"{HISTORICAL}-{host}.json")
        if live["host"] != host or live["plugstack"]["sha256"] != digest(previous["plugstack"].encode()):
            raise ValueError(f"{host}: live hook differs from the recorded predecessor")
    if args.retry_trajectory:
        run = "ambit-worker-profiles-traj-t988"
        freeze(root, "ambit-worker-profiles-traj-t905", run, "observer-qualification", {"a-inline", "a-deferred"})
        print(pin(root / run / "plan.json"))
        return
    for label, template, suffix, purpose, cases in [
        ("traj-t", "traj-t905", "990", "observer-calibration", set()),
        ("heat-sh", "heat-sh905", "990", "observer-qualification", {"a-direct"}),
        ("traj-t", "traj-t905", "989", "observer-qualification", {"a-inline", "a-deferred"}),
    ]:
        freeze(root, "ambit-worker-profiles-" + template, "ambit-worker-profiles-" + label + suffix, purpose, cases)
    previous = read(root / "paper-five-block-trajectory-05/after-ambit-worker-profiles-traj-t270.json")
    manifest = dict(schema=previous["schema"], workflows={}, sealed={})
    for workflow, label in (("heat", "heat-sh"), ("trajectory", "traj-t")):
        study = previous["workflows"][workflow]
        slots = []
        for index, slot in enumerate(study["blocks"][0]["slots"], 991):
            run = f"ambit-worker-profiles-{label}{index}"
            plan = freeze(root, slot["id"].split("/")[0], run, "agent-qualification")
            name = f"{run}/plan.json"
            checksum = manifest["sealed"][name] = pin(root / name)
            slots.append(dict(id=run + "/agent", profile=slot["profile"], plan_sha256=checksum,
                              binding=assignment_binding(plan, False)))
        manifest["workflows"][workflow] = dict(study, kind="qualification", campaign="seqpacket-preview-v1",
                                                blocks=[dict(id=workflow + "-01", slots=slots)])
    destination = root / "seqpacket-campaign-previews-001.json"
    save_record(destination, manifest)
    print(pin(destination))


if __name__ == "__main__":
    main()
