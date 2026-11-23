"""Materialize one immutable, local White Lion qualification input bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
ANSIBLE = ROOT / "deploy/ansible"
FILES = ANSIBLE / "files"
CONTROLS = ["lost-reply", "missing", "worker-fetch", "login-fetch"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="ambit-worker-profiles-noaa-hcNNN (controls) or -haNNN (model)")
    parser.add_argument("--controls", type=Path, help="scoped replay from the qualified controls, for a model run")
    args = parser.parse_args()
    if not re.fullmatch(r"ambit-worker-profiles-noaa-h[ca][0-9]{3}", args.run):
        parser.error("invalid qualification ID")
    reference = json.loads((ROOT / "temp/noaa-profile-agent-campaign-20261121/plan.json").read_bytes())
    paths = {name: ROOT / name for name in (
        "src/ambit/common_agent_terminal.py", "src/ambit/common_noaa_submission.py", "src/ambit/hermes_trial_binding.py",
        "src/ambit/hermes_science_trial.py", "src/ambit/noaa_oisst_workflow.py", "src/ambit/noaa_oisst_controller.py",
        "src/ambit/worker_execution_profiles.py")}
    paths.update({"backend.py": FILES / "noaa_oisst_worker_profiles_fixed_v01.py",
                  "contract/workflow.py": paths["src/ambit/noaa_oisst_workflow.py"],
                  "contract/profile.py": paths["src/ambit/worker_execution_profiles.py"],
                  "contract/worker.py": FILES / "common_noaa_rank_v01.py",
                  "contract/profile_probe.py": FILES / "noaa_oisst_profile_worker_v01.py",
                  "contract/mount_probe.py": FILES / "lammps_profile_worker_v01.py",
                  "plugin/__init__.py": FILES / "ambit_hermes_backend/__init__.py",
                  "plugin/plugin.yaml": FILES / "ambit_hermes_backend/plugin.yaml"})
    payload = {name: path.read_text() for name, path in paths.items()}
    pins = {name: hashlib.sha256(content.encode()).hexdigest() for name, content in payload.items()}
    entry = (FILES / "hermes_trial_entry_v01.py").read_text()
    pins["entry"] = hashlib.sha256(entry.encode()).hexdigest()
    wrapper = ANSIBLE / "noaa_oisst_worker_profiles_fixed_v01.yml"
    pins["launcher_play"] = hashlib.sha256(wrapper.read_bytes()).hexdigest()
    control_digest, fixed_interface = None, None
    if "-ha" in args.run:
        if not args.controls:
            parser.error("a fixed control replay is required")
        control = json.loads(args.controls.read_bytes())
        if (control.get("schema") != "ambit.hermes-qualification-replay/v0.2" or control.get("passed") is not True
                or control.get("controls") != CONTROLS or control.get("source_pins") != pins
                or control.get("fixture_pins") != reference["fixture_pins"]
                or control.get("deployment_pins") != reference["deployment_pins"]):
            parser.error("fixed control replay disagrees with this runtime or fixture")
        control_digest = hashlib.sha256(args.controls.read_bytes()).hexdigest()
        fixed_interface = control["interface"]
    elif args.controls:
        parser.error("control bundle cannot depend on a control replay")
    bundle = dict(schema="ambit.hermes-qualification-input/v0.2", run_id=args.run, stage="obs-stage-20261121-worker-profiles-001",
                  profile="A", cases=["agent"] if control_digest else CONTROLS,
                  files=payload, source_pins=pins, entry=entry, fixed_control_sha256=control_digest,
                  fixed_interface=fixed_interface,
                  fixture_pins=reference["fixture_pins"], deployment_pins=reference["deployment_pins"])
    root = ROOT / "temp" / args.run
    root.mkdir(mode=0o700)
    target = root / "bundle.json"
    with target.open("xb") as output:
        output.write((json.dumps(bundle, sort_keys=True) + "\n").encode())
    target.chmod(0o400)
    print(hashlib.sha256(target.read_bytes()).hexdigest(), target)


if __name__ == "__main__":
    main()
