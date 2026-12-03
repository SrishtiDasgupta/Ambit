"""Freeze the paper population and bind the agent-only launch inputs."""

import argparse
import json
from pathlib import Path
import re
from types import SimpleNamespace

from .attributed_operations import checked, digest, encode
from .common_agent_terminal import HERMES_COMMIT, save_record
from .hermes_foreground_contract import VERSION
from .hermes_noaa_revision import task_prompt
from .hermes_scheduler_revision import MEASURED_EXECUTION
from .noaa_oisst_controller import MODEL, PROVIDER
from .study_population import read_pinned
from .workflow_agent_qualification import WORKFLOWS, bind_measured_execution

LAUNCH_PATH = "paper-agent/v1"
HOOK = "src/ambit/hermes_trial_binding.py"
ORDERS = {
    "noaa": "BACD ABDC DCAB CDBA DBAC CABD ACDB BDCA DBCA BADC",
    "heat": "DCBA BADC CBAD ADCB CBDA DCAB ADBC BACD CBAD ADCB",
    "trajectory": "DBCA CABD ACDB BDAC BCDA CBAD DABC ADCB DACB ADBC",
    "ensemble": "CDBA BACD DBAC ACDB ABDC CABD DCAB BDCA DCAB CBDA",
}


def assignment_binding(plan: dict, noaa: bool) -> dict:
    if noaa:
        inventory = plan["design"]["inventory"]
        profile = plan["profile"]
        prompt = task_prompt(SimpleNamespace(inventory=inventory, profile=profile))
        predecessors = plan["previous_sessions"]
    else:
        assignment = plan["agent_assignment"]
        inventory, profile, prompt = (assignment[k] for k in ("inventory", "profile", "prompt"))
        predecessors = plan["qualification_predecessors"]
    return dict(profile=profile, execution_contract=plan["execution_contract"],
                adapter=plan.get("adapter_revision", plan.get("schema")),
                terminal=plan["foreground_contract"], model=plan["model"], hook_sha256=digest(plan["files"][HOOK].encode()),
                prompt_sha256=digest(prompt.encode()), inventory_sha256=digest(encode(inventory)),
                hosts=sorted(plan["hosts"]), predecessors=predecessors, stage=plan["stage"])


def validate_binding(plan: dict, slot: dict, workflow: str, hook: str) -> dict:
    noaa = workflow == "NOAA"
    run, _, role = slot["id"].partition("/")
    binding = assignment_binding(plan, noaa)
    if (plan["run_id"] != run or role != "agent" or slot["profile"] != binding["profile"]
            or binding != slot["binding"] or plan.get("launch_path") != LAUNCH_PATH):
        raise ValueError("frozen assignment binding differs")
    if (binding["execution_contract"] != MEASURED_EXECUTION or binding["model"] != MODEL
            or binding["terminal"]["version"] != VERSION or binding["hook_sha256"] != hook):
        raise ValueError("installed controller contract differs")
    if (set(binding["hosts"]) != set(binding["predecessors"])
            or not all(re.fullmatch(r"obs-live-[a-z0-9-]+", value) for value in binding["predecessors"].values())
            or not re.fullmatch(r"obs-stage-[a-z0-9-]+", binding["stage"])):
        raise ValueError("assignment lacks a valid predecessor for each host")
    if noaa:
        if plan["purpose"] != "demo" or plan["cases"] != ["agent"]:
            raise ValueError("NOAA paper slot must dispatch exactly one agent")
    elif (plan["purpose"] != "agent-qualification" or plan["assignments"]
          or plan["agent_assignment"]["id"] != slot["id"]):
        raise ValueError("paper slot must dispatch exactly one agent")
    if workflow == "lammps-lj-pair-histogram/v1":
        from . import trajectory_controls
        if plan["files"]["src/ambit/trajectory_controls.py"] != Path(trajectory_controls.__file__).read_text():
            raise ValueError("trajectory agent package contains a different validator")
        trajectory_controls.validate_plan(plan, plan["checker_sha256"])
    return binding


def freeze(template: Path, pin: str, evidence: Path, destination: Path, *, diagnostics: bool = False) -> None:
    repository = Path(__file__).resolve().parents[2]
    evidence = evidence.resolve()
    template_name = template.resolve().relative_to(evidence).as_posix()
    baseline = checked(json.loads(read_pinned(evidence, template_name, pin)), "ambit.study-campaign/v1")
    runs = {"noaa": "noaa-ra907", "heat": "heat-sh905", "trajectory": "traj-t905", "ensemble": "ens-e905"}
    sealed = {name: digest for name, digest in baseline["sealed"].items()
              if name.startswith(("ambit-ensemble-fixture-", "ambit-traj-reference-",
                                  "policy-calibration-", "policy-separation-002-"))}
    outputs = {}
    for name, suffix in runs.items():
        old = "ambit-worker-profiles-" + suffix
        filename = "bundle.json" if name == "noaa" else "plan.json"
        original = f"{old}/{filename}"
        original_pin = baseline["sealed"][original]
        base = read_pinned(evidence, original, original_pin)
        study = baseline["workflows"][name]
        spec = study["specification"]
        sealed[spec["path"]] = spec["sha256"]
        blocks = []
        number = 910 if diagnostics else 201
        orders = ["A"] if diagnostics else ORDERS[name].split()
        for block_index, order in enumerate(orders, 1):
            slots = []
            for profile in order:
                is_noaa = name == "noaa"
                label = ("noaa-ra" if diagnostics else "noaa-rm") if is_noaa else WORKFLOWS[name][0]
                run = f"ambit-worker-profiles-{label}{number}"
                number += 1
                folder = evidence / run
                plan = json.loads(base)
                plan.update(run_id=run, launch_path=LAUNCH_PATH, model=MODEL, provider=PROVIDER,
                            hermes_commit=HERMES_COMMIT)
                bind_measured_execution(plan, evidence, "003", repository, name)
                if is_noaa:
                    plan.update(profile=profile, cases=["agent"], purpose="demo")
                    plan["measured_trial_play_sha256"] = digest((repository / "deploy/ansible/hermes_science_trial_v01.yml").read_bytes())
                    plan["source_pins"].update({key: digest(payload.encode()) for key, payload in plan["files"].items()})
                    plan["design"]["sources"] = plan["source_pins"]
                else:
                    match = next(row for row in plan["assignments"] if row["profile"] == profile)
                    assignment = {key: match[key] for key in ("profile", "prompt", "inventory")}
                    assignment["id"] = run + "/agent"
                    plan.update(assignments=[], agent_assignment=assignment)
                    play = WORKFLOWS[name][1] + "_trial.yml"
                    plan["play_sha256"] = digest((repository / "deploy/ansible" / play).read_bytes())
                    if name == "trajectory":
                        module = "src/ambit/trajectory_controls.py"
                        plan["files"][module] = (repository / module).read_text()
                folder.mkdir(mode=0o700)
                for host in plan["hosts"]:
                    source = evidence / old / f"preflight-{host}.json"
                    if source.is_file():
                        with (folder / source.name).open("xb") as stream:
                            stream.write(source.read_bytes())
                target = folder / filename
                save_record(target, plan)
                plan_sha = digest(target.read_bytes())
                sealed[target.relative_to(evidence).as_posix()] = plan_sha
                slot = dict(id=run + "/agent", profile=profile, plan_sha256=plan_sha,
                            binding=assignment_binding(plan, is_noaa))
                if name == "ensemble":
                    preview = folder / "preview.json"
                    save_record(preview, {"plan_sha256": plan_sha,
                                          "preview_sha256": plan["qualification_preview_sha256"]})
                    preview_name = preview.relative_to(evidence).as_posix()
                    slot["preview_sha256"] = sealed[preview_name] = digest(preview.read_bytes())
                slots.append(slot)
            if diagnostics:
                slots.extend(dict(id=f"{name}-not-assigned-{profile}/agent", profile=profile) for profile in "BCD")
            blocks.append(dict(id=f"{name}-{block_index:02d}", slots=slots))
        outputs[name] = dict(study, kind="qualification" if diagnostics else "paper", interface=MEASURED_EXECUTION,
                             campaign="isc-policy-release-v1", blocks=blocks)
    save_record(destination, dict(schema="ambit.study-campaign/v1", workflows=outputs, sealed=sealed))
    print(digest(destination.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("digest")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--diagnostics", action="store_true")
    args = parser.parse_args()
    freeze(args.template, args.digest, Path("temp"), args.destination, diagnostics=args.diagnostics)
