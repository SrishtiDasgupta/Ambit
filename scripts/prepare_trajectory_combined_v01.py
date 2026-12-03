"""Freeze a new five-block trajectory series from preserved paper plans."""

from hashlib import sha256
import json
from pathlib import Path
import tarfile

from src.ambit.campaign_observer_release import COMBINED_STAGE, selection
from src.ambit.common_agent_terminal import save_record
from src.ambit.noaa_fixed_b_qualification import HOSTS, pin
from src.ambit.study_population import TRAJECTORY_COMBINED_CAMPAIGN
from src.ambit.study_release import assignment_binding
from src.ambit.trajectory_controls import validate_plan


ROOT = Path("temp")
OPERATOR = ROOT / "trajectory-combined-20261125"
PAPER = ROOT / "paper-five-block-trajectory-05"
PREFIX = "ambit-worker-profiles-traj-"
PREDECESSOR = "obs-live-worker-profiles-traj-t270"


def read(path):
    return json.loads(path.read_bytes())


def freeze(run: str, plan: dict, preflight: dict, purpose: str) -> Path:
    plan.update(run_id=run, stage=COMBINED_STAGE, purpose=purpose,
                qualification_predecessors=dict.fromkeys(HOSTS, PREDECESSOR))
    for host, requirements in plan["hosts"].items():
        source = ROOT / f"{COMBINED_STAGE}-{host}.json"
        staged = read(source)
        requirements.update(release=staged["release_id"], manifest_sha256=pin(source),
                            scope=staged["capture_profile"]["filesystem_capture_cgroup"])
    if purpose == "agent-qualification":
        plan["agent_assignment"]["id"] = run + "/agent"
    else:
        plan.pop("agent_assignment", None)
        if purpose == "observer-calibration":
            plan["assignments"] = []
        else:
            for row in plan["assignments"]:
                row["id"] = run + "/" + row["case"]
    plan["observer_release"] = selection(ROOT, plan)
    module = "src/ambit/trajectory_controls.py"
    plan["files"][module] = Path(module).read_text()
    if purpose != "observer-calibration":
        validate_plan(plan, plan["checker_sha256"])
    if pin(Path("deploy/ansible/trajectory_trial.yml")) != plan["play_sha256"]:
        raise ValueError("trajectory launch play differs from the preserved plan")
    folder = ROOT / run
    folder.mkdir(mode=0o700)
    for host, payload in preflight.items():
        with (folder / f"preflight-{host}.json").open("xb") as out:
            out.write(payload)
    target = folder / "plan.json"
    save_record(target, plan)
    return target


def main() -> None:
    previous_path = PAPER / ("after-" + PREFIX + "t270.json")
    if pin(previous_path) != "246a76ca9420a6e811ce79a7b023b343f26a3609ebeb9ebccb1db8d65939a244":
        raise ValueError("the closed historical manifest changed")
    previous = read(previous_path)
    study = previous["workflows"]["trajectory"]
    certificate = read(PAPER / "NFS-VERIFIED.json")
    source = PAPER / "analysis-and-evidence.tar.gz"
    if pin(source) != certificate["files"][source.name]:
        raise ValueError("the archived historical evidence differs")
    sealed = {name: value for name, value in previous["sealed"].items()
              if name.startswith(("ambit-traj-reference-", "policy-calibration-", "policy-separation-002-"))}
    spec = study["specification"]
    sealed[spec["path"]] = spec["sha256"]
    for name, value in sealed.items():
        if pin(ROOT / name) != value:
            raise ValueError(f"dependency digest differs: {name}")
    blocks = []
    with tarfile.open(source) as archive:
        requested = {slot["id"].split("/")[0] for block in study["blocks"][:5] for slot in block["slots"]}
        suffixes = {"plan.json", *(f"preflight-{host}.json" for host in HOSTS)}
        plans = {}
        for member in archive:
            path = Path(member.name)
            if path.parent.name in requested and path.name in suffixes and path.parts[0] == "temp":
                plans[path.parent.name, path.name] = archive.extractfile(member).read()
        for index, block in enumerate(study["blocks"][:5]):
            slots = []
            for offset, old_slot in enumerate(block["slots"]):
                old = old_slot["id"].split("/")[0]
                run = PREFIX + f"t{301+4*index+offset}"
                original = plans[old, "plan.json"]
                if sha256(original).hexdigest() != old_slot["plan_sha256"]:
                    raise ValueError("frozen historical trial digest differs")
                plan = json.loads(original)
                target = freeze(run, plan, {host: plans[old, f"preflight-{host}.json"] for host in HOSTS},
                                "agent-qualification")
                checksum = pin(target)
                sealed[target.relative_to(ROOT).as_posix()] = checksum
                slots.append(dict(id=run + "/agent", profile=old_slot["profile"], plan_sha256=checksum,
                                  binding=assignment_binding(plan, False)))
            blocks.append(dict(id=block["id"], slots=slots))
    supplement = ROOT / "lammp-working-cleanup-20261125/controller-supplement.tar.gz"
    receipt = read(supplement.with_name("preserved.json"))
    if pin(supplement) != receipt["files"][supplement.name]:
        raise ValueError("qualification template archive differs")
    with tarfile.open(supplement) as archive:
        old = f"temp/{PREFIX}t981"
        original = archive.extractfile(old + "/plan.json").read()
        preflight = {h: archive.extractfile(f"{old}/preflight-{h}.json").read() for h in HOSTS}
        for suffix, purpose in (("978", "observer-calibration"), ("979", "observer-qualification")):
            target = freeze(PREFIX + "t" + suffix, json.loads(original), preflight, purpose)
            print(target, pin(target))
    output = OPERATOR / "manifest.json"
    save_record(output, dict(schema=previous["schema"], sealed=sealed,
                             workflows={"trajectory": dict(study, campaign=TRAJECTORY_COMBINED_CAMPAIGN, blocks=blocks)}))
    print(output, pin(output))


if __name__ == "__main__":
    main()
