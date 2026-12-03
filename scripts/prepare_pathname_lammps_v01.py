"""Freeze a single off-paper deferred LAMMPS control against the staged pathname build."""
import argparse
import json
from pathlib import Path
import re
import shutil

from src.ambit.campaign_observer_release import PATHNAME_STAGE, selection
from src.ambit.common_agent_terminal import save_record
from src.ambit.noaa_fixed_b_qualification import HISTORICAL, pin
from src.ambit.trajectory_controls import validate_plan
from src.ambit.worker_profile_replay import HOSTS


def freeze(root: Path, run: str, previous: str) -> str:
    if not re.fullmatch(r"ambit-worker-profiles-traj-t9\d{2}", run):
        raise ValueError("expected a fresh off-paper LAMMPS ID")
    template = root / "ambit-worker-profiles-traj-t905"
    plan = json.loads((template / "plan.json").read_bytes())
    plan.update(run_id=run, purpose="observer-qualification", stage=PATHNAME_STAGE,
                qualification_predecessors=dict.fromkeys(HOSTS, previous))
    plan.pop("agent_assignment")
    case, = [row for row in plan["assignments"] if row["case"] == "a-deferred"]
    plan["assignments"] = [dict(case, id=run + "/a-deferred")]
    plan["files"]["src/ambit/trajectory_controls.py"] = Path("src/ambit/trajectory_controls.py").read_text()
    for host, requirements in plan["hosts"].items():
        source = template / f"preflight-{host}.json"
        base = root / f"{HISTORICAL}-{host}.json"
        if requirements["preflight_sha256"] != pin(source) or requirements["manifest_sha256"] != pin(base):
            raise ValueError(f"previous scientific preflight changed on {host}")
        stage = root / f"{PATHNAME_STAGE}-{host}.json"
        manifest = json.loads(stage.read_bytes())
        requirements.update(release=manifest["release_id"], manifest_sha256=pin(stage),
                            scope=manifest["capture_profile"]["filesystem_capture_cgroup"])
    plan["observer_release"] = selection(root, plan)
    validate_plan(plan, pin(Path("src/ambit/trajectory_science.py")))
    dest = root / run
    dest.mkdir(mode=0o700)
    for host in HOSTS:
        shutil.copyfile(template / f"preflight-{host}.json", dest / f"preflight-{host}.json")
    save_record(dest / "plan.json", plan)
    return pin(dest / "plan.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    parser.add_argument("predecessor")
    args = parser.parse_args()
    print(freeze(Path("temp"), args.run, args.predecessor))
