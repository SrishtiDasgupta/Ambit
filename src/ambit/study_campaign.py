"""Run an off-paper assignment or rebuild study products from a sealed inventory."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .attributed_operations import checked, digest, encode, publication
from .study_population import (ENSEMBLE_ARCHIVE_SERIES, assemble, is_archive_ensemble, is_combined_trajectory,
                               read_pinned, require_paper_blocks, validate_population)
from .study_provenance import verify

LAUNCHERS = {"heat": ("heat", "heat-sh"), "lammps-lj-pair-histogram/v1": ("trajectory", "traj-t"),
             "gr4j-shared-input/v1": ("ensemble", "ens-e")}


def paper_assignment(root: Path, campaign: dict, workflow: str, slot_id: str, *, preview: bool) -> dict:
    from .study_release import HOOK, validate_binding

    study = campaign["workflows"][workflow]
    if study["kind"] not in ("qualification", "paper"):
        raise ValueError("operator requires a frozen paper or diagnostic population")
    if study["kind"] == "paper":
        require_paper_blocks(study)
    population = validate_population(study)
    slot = next((slot for _, slot in population if slot["id"] == slot_id), None)
    if slot is None:
        raise ValueError("qualification slot is not assigned")
    if not preview and study["kind"] == "paper":
        remaining = [row["id"] for _, row in population if row.get("raw") is None and not row.get("operator")]
        if not remaining or slot_id != remaining[0]:
            raise ValueError("paper assignment is out of the frozen profile order")
    run = slot_id.partition("/")[0]
    noaa = study["workflow"] == "NOAA"
    label = ("noaa-rm" if study["kind"] == "paper" else "noaa-ra") if noaa else LAUNCHERS[study["workflow"]][1]
    series = "2[0-9]{2}" if study["kind"] == "paper" else "9[0-9]{2}"
    combined = study["kind"] == "paper" and is_combined_trajectory(study)
    if combined:
        series = "(30[1-9]|31[0-9]|320)"
    archive = study["kind"] == "paper" and is_archive_ensemble(study)
    if not re.fullmatch(f"ambit-worker-profiles-{ENSEMBLE_ARCHIVE_SERIES if archive else label + series}", run):
        raise ValueError("run identity differs from the frozen collection series")
    name = f"{run}/" + ("bundle.json" if noaa else "plan.json")
    pin = slot["plan_sha256"]
    if campaign["sealed"].get(name) != pin:
        raise ValueError("assignment package digest differs from sealed inventory")
    plan = json.loads(read_pinned(root, name, pin))
    observer = None
    if not noaa:
        from .campaign_observer_release import COMBINED_STAGE, require_common_stage, select
        require_common_stage([row for _, row in population])
        observer = select(root, plan)
        if combined and (observer is None or observer["stage"] != COMBINED_STAGE):
            raise ValueError("combined trajectory campaign requires the pinned observer")
    hook = digest(Path(__file__).with_name("hermes_trial_binding.py").read_bytes())
    binding = validate_binding(plan, slot, study["workflow"], hook)
    if archive:
        from .ensemble_controls import ARCHIVE_ADAPTER
        if binding["adapter"] != ARCHIVE_ADAPTER:
            raise ValueError("three-source study requires the qualified GR4J adapter")
    if workflow == "ensemble":
        preview_name = f"{run}/preview.json"
        preview_pin = slot.get("preview_sha256")
        if not preview_pin or campaign["sealed"].get(preview_name) != preview_pin:
            raise ValueError("ensemble preview is missing from the frozen assignment")
        preview_receipt = json.loads(read_pinned(root, preview_name, preview_pin))
        if preview_receipt != {"plan_sha256": pin, "preview_sha256": plan["qualification_preview_sha256"]}:
            raise ValueError("ensemble preview does not bind this plan")
    play = ("hermes_science_trial_v01" if noaa else {"noaa": "", "heat": "seeded_heat"}.get(workflow, workflow) + "_trial")
    play_path = Path(__file__).resolve().parents[2] / f"deploy/ansible/{play}.yml"
    if plan.get("measured_trial_play_sha256" if noaa else "play_sha256") != digest(play_path.read_bytes()):
        raise ValueError("assignment launch play changed")
    if any((root / run / value).exists() for value in
           ("launch-intent.json", "observer-activate.log", "runtime-pins.log", "agent-play.log", "agent-records.tar.gz")):
        raise ValueError("assignment has already been attempted")
    command = (["/bin/bash", "deploy/ansible/run_hermes_qualification_v01.sh", run, plan["previous_stage"],
                binding["predecessors"]["white-lion-login"]] if noaa else
               ["/bin/bash", "deploy/ansible/run_workflow_agent_qualification_v01.sh", workflow, run, pin])
    if not preview:
        from .attributed_journal import ordinary_records
        from .common_agent_terminal import save_record
        from .study_site_policy import accepted

        env = os.environ.copy()
        if noaa:
            env.update(AMBIT_HERMES_BUNDLE_PIN=pin,
                       AMBIT_HERMES_PYTHON="/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python")
        save_record(root / run / "launch-intent.json", {"slot": slot_id, "plan_sha256": pin, "command": command})
        if noaa:
            with (root / run / "storage.log").open("xb") as log:
                subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh",
                                "deploy/ansible/campaign_storage_preflight.yml", "-e", "campaign_require_storage=true"],
                               check=True, stdout=log, stderr=subprocess.STDOUT,
                               env=dict(env, AMBIT_ANSIBLE_LIMIT=":".join(binding["hosts"])))
        outcome = subprocess.run(command, check=False, env=env)
        archive = root / run / "agent-records.tar.gz"
        if archive.is_file():
            _, members = ordinary_records(root / run, "agent")
            vars = json.dumps(dict(policy_assignment=run, policy_job_ids=sorted(accepted(members))))
            subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh",
                            "deploy/ansible/policy_separation_preflight_v01.yml", "-e", vars],
                           check=True, env=dict(env, AMBIT_ANSIBLE_LIMIT=":".join(binding["hosts"])))
            subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh",
                            "deploy/ansible/policy_measured_install_receipts_v01.yml",
                            "-e", f"policy_install_run={run}"],
                           check=True, env=dict(env, AMBIT_ANSIBLE_LIMIT="white-lion-login"))
        outcome.check_returncode()
    result = dict(slot=slot_id, package_sha256=pin, invocation=command, agent_cases=["agent"],
                  fixed_cases=[], **binding, **({"provider_calls": 0, "slurm_submissions": 0} if preview else {}))
    if observer is not None:
        result["observer_release"] = observer
    return result


def qualification_command(study: dict, slot_id: str) -> list[str]:
    if study.get("kind") != "qualification":
        raise ValueError("paper dispatch is held")
    slot = next((s for _, s in validate_population(study) if s["id"] == slot_id), None)
    if slot is None:
        raise ValueError("qualification slot is not assigned")
    run, _, role = slot_id.partition("/")
    pin = slot["plan_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", pin):
        raise ValueError("qualification launch requires an exact frozen plan digest")
    if study["workflow"] == "NOAA":
        if role != "agent" or not re.fullmatch(r"ambit-worker-profiles-noaa-ra9[0-9]{2}", run):
            raise ValueError("collection requires an off-paper NOAA demo ID")
        stage, session = slot["previous_stage"], slot["previous_session"]
        if not re.fullmatch(r"obs-stage-[a-z0-9-]+", stage) or not re.fullmatch(r"obs-live-[a-z0-9-]+", session):
            raise ValueError("invalid observer predecessor")
        return ["/bin/bash", "deploy/ansible/run_hermes_qualification_v01.sh", run, stage, session]
    workflow, label = LAUNCHERS[study["workflow"]]
    if role != "agent" or not re.fullmatch(f"ambit-worker-profiles-{label}9[0-9]{{2}}", run):
        raise ValueError("collection requires an off-paper run ID")
    return ["/bin/bash", "deploy/ansible/run_workflow_agent_qualification_v01.sh", workflow, run, pin]


def stage_record(source: Path, output: Path, name: str, expected: str) -> None:
    key = Path(name)
    origin = (source / key).resolve()
    if key.is_absolute() or ".." in key.parts or not origin.is_relative_to(source.resolve()):
        raise ValueError("sealed record escapes evidence root")
    target = output / key
    target.parent.mkdir(parents=True, exist_ok=True)
    sha = sha256()
    with origin.open("rb") as inp, target.open("xb") as out:
        for chunk in iter(lambda: inp.read(1024 * 1024), b""):
            sha.update(chunk)
            out.write(chunk)
    if sha.hexdigest() != expected:
        target.unlink()
        raise ValueError(f"sealed record digest differs: {name}")


def derive(root: Path, workflow: str, slot: dict, inventory: dict, destinations: dict) -> dict:
    run_name = slot["id"].partition("/")[0]
    if workflow == "NOAA" and "block_manifest" not in slot["raw"]:
        from .measured_noaa_replay import publish, report
        run_name, _, role = slot["id"].partition("/")
        if role != "agent" or not re.fullmatch(r"ambit-worker-profiles-noaa-(ra9|rm2)[0-9]{2}", run_name):
            raise ValueError("expected a measured NOAA agent qualification")
        if inventory[f"{run_name}/bundle.json"] != slot["plan_sha256"]:
            raise ValueError("NOAA measured bundle differs from assigned digest")
        run = root / run_name
        folder, prefix = run / "campaign-derived", ""
        replay = run / "campaign-replay.json"
        replay.write_bytes(encode(report(run)))
        publish(run, replay, folder)
    elif workflow == "NOAA":
        from .noaa_campaign_block import load_block
        from .noaa_campaign_block_publication import HISTORICAL_RECEIPTS, publish_block
        name = slot["raw"]["block_manifest"]
        block = root / name
        if block.parent != root or name not in inventory:
            raise ValueError("NOAA block is outside the sealed inventory")
        if name not in destinations:
            definition = load_block(block, inventory[name])
            folder = root / "noaa-derived" / block.stem
            folder.parent.mkdir(exist_ok=True)
            overrides = HISTORICAL_RECEIPTS if definition["campaign_block"] == 1 else {}
            publish_block(block, inventory[name], folder, overrides, contain_disagreements=True)
            destinations[name] = folder
        folder, prefix = destinations[name], ""
    else:
        run_name, _, role = slot["id"].partition("/")
        launcher, label = LAUNCHERS[workflow]
        if role != "agent" or not re.fullmatch(f"ambit-worker-profiles-{label}[0-9]{{3}}", run_name):
            raise ValueError("raw workflow slot has the wrong run identity")
        run = root / run_name
        folder = run / "campaign-derived"
        plan_path = f"{run_name}/plan.json"
        if plan_path not in inventory or slot.get("plan_sha256", inventory[plan_path]) != inventory[plan_path]:
            raise ValueError("workflow plan differs from sealed assignment")
        if launcher == "heat":
            from .seeded_heat_agent_publication import publish
            from .workflow_agent_result import report
            replay = run / "campaign-replay.json"
            replay.write_bytes(encode(report(run)))
            publish(run, replay, folder)
        elif launcher == "trajectory":
            from .trajectory_publication import publish
            publish(run, folder, live=True)
        else:
            from .ensemble_publication import publish
            publish(run, folder, live=True)
        prefix = folder.relative_to(root).as_posix() if launcher == "ensemble" else ""
    table = folder / "table" / "manifest.json"
    location = {"manifest": table.relative_to(root).as_posix(), "sha256": digest(table.read_bytes()),
                "source_prefix": prefix}
    admission = folder / "admission.json"
    if admission.is_file() and workflow in ("lammps-lj-pair-histogram/v1", "gr4j-shared-input/v1"):
        location["recount"] = {"path": admission.relative_to(root).as_posix(),
                               "sha256": digest(admission.read_bytes()), "case": role}
    historical_recount = folder / "recount.json"
    if workflow == "NOAA" and historical_recount.is_file():
        location["recount"] = {"path": historical_recount.relative_to(root).as_posix(),
                               "sha256": digest(historical_recount.read_bytes()), "case": slot["id"],
                               "historical_noaa": True}
    plan_path = root / run_name / ("bundle.json" if workflow == "NOAA" else "plan.json")
    if plan_path.relative_to(root).as_posix() in inventory:
        plan = json.loads(plan_path.read_bytes())
        if plan.get("execution_contract") == "ambit.measured-execution/v1":
            from .study_site_policy import derive as policy
            location["policy"] = policy(root, run_name, plan, inventory, slot["raw"].get("site_boundary"))
        archive = f"{run_name}/agent-records.tar.gz"
        if archive in inventory:
            from .attributed_journal import ordinary_records
            _, members = ordinary_records(root / run_name, "agent")
            outcome = "journal/hermes-outcome.json"
            if outcome in members:
                provider = json.loads(members[outcome])
                error = provider.get("error")
                location["provider"] = {"state": "failed" if error else "returned", "error": error,
                                        "archive": archive, "member": outcome}
    return location


def rebuild(campaign: dict, campaign_raw: bytes, evidence: Path, destination: Path, *,
            route_definition: dict | None = None, source_masks: set[str] | None = None,
            trajectory_rank_evidence: str | None = None) -> None:
    checked(campaign, "ambit.study-campaign/v1")
    if trajectory_rank_evidence is not None:
        selected = campaign["workflows"].get(trajectory_rank_evidence, {})
        if selected.get("workflow") != "lammps-lj-pair-histogram/v1":
            raise ValueError("rank evidence requires a LAMMPS trajectory study in this manifest")
        if source_masks:
            raise ValueError("full rank evidence cannot be exported with withheld sources")
    with publication(destination) as output:
        root = output / "evidence"
        root.mkdir()
        inventory = campaign["sealed"]
        for name, expected in sorted(inventory.items()):
            stage_record(evidence, root, name, expected)
        lock = root / "campaign-lock.json"
        with lock.open("xb") as stream:
            stream.write(campaign_raw)
        work = output / "workflows"
        work.mkdir()
        for name, study in sorted(campaign["workflows"].items()):
            if not re.fullmatch(r"[a-z0-9-]+", name):
                raise ValueError("invalid study name")
            folders = {}
            supplements = dict(inventory) if route_definition else {}
            for _, slot in validate_population(study):
                if slot.get("raw") is not None:
                    slot["operations"] = derive(root, study["workflow"], slot, inventory, folders)
                    if route_definition and study["workflow"] == "gr4j-shared-input/v1":
                        replay = Path(slot["operations"]["manifest"]).parents[1] / "qualification.json"
                        if (root / replay).is_file():
                            supplements[replay.as_posix()] = digest((root / replay).read_bytes())
            manifest = root / f"derived-study-{name}.json"
            raw = encode(dict(study, campaign_manifest_sha256=digest(campaign_raw)))
            with manifest.open("xb") as stream:
                stream.write(raw)
            results = work / name
            assemble(manifest, digest(raw), root, results)
            audit = verify(results, root)
            if audit["unresolved"]:
                raise ValueError(f"{name} has unresolved figure evidence references")
            (results / "evidence-audit.json").write_bytes(encode(audit))
            if route_definition:
                from .study_history import publish
                publish(results / "table", root, results / "history", results / "measurement-spec.json",
                        route_definition, supplement=supplements, masks=source_masks, population=json.loads(raw))
            if name == trajectory_rank_evidence:
                from .trajectory_rank_evidence import publish_study

                trials = json.loads((results / "table/manifest.json").read_bytes())["trials"]
                publish_study(root, study, inventory, digest(campaign_raw), trials, results / "rank-evidence")


def seal_assignment(root: Path, campaign: dict, workflow: str, identifier: str, output: Path) -> None:
    """Record a closed operator attempt in a fresh inventory, retaining the frozen slot."""
    from .common_agent_terminal import save_record

    study = campaign["workflows"][workflow]
    slot, = [slot for _, slot in validate_population(study) if slot["id"] == identifier]
    if slot.get("raw") is not None:
        raise ValueError("assignment has already been sealed")
    run = identifier.partition("/")[0]
    scope = (f"ambit-worker-profiles-{ENSEMBLE_ARCHIVE_SERIES}" if is_archive_ensemble(study) else
             r"ambit-worker-profiles-traj-t(30[1-9]|31[0-9]|320)" if is_combined_trajectory(study)
             else r"ambit-worker-profiles-(noaa-r[am]|heat-sh|traj-t|ens-e)[29][0-9]{2}")
    if not re.fullmatch(scope, run):
        raise ValueError("invalid collection identity")
    folder = root / run
    if not (folder / "agent-records.tar.gz").is_file():
        raise ValueError("no ordinary archive; an operator start disposition is required")
    filename = "bundle.json" if study["workflow"] == "NOAA" else "plan.json"
    plan = json.loads(read_pinned(root, f"{run}/{filename}", slot["plan_sha256"]))
    observer_paths = []
    if filename == "plan.json" and "observer_release" in plan:
        from .campaign_observer_release import select
        observer = select(root, plan)
        for host, expected in observer["hosts"].items():
            restoration = folder / f"observer-restored-{host}.json"
            state = json.loads(restoration.read_bytes())
            if ((state["final"]["host"], state["final"]["release"], state["final"]["session"])
                    != (host, expected["previous_release"], expected["previous_session"])
                    or state["rollback"]["restored"] is not True):
                raise ValueError(f"{host}: candidate predecessor restoration is unverified")
            observer_paths.extend([restoration, root / f'{observer["stage"]}-{host}.json',
                                   root / f'{observer["previous_stage"]}-{host}.json',
                                   root / f'{expected["previous_session"]}-{host}.json'])
    patterns = ("launch-intent.json", "agent-*.json", "agent-records.tar.gz", "preflight-*.json", "observer-check-*.json",
                "observer-stop-*.json", "final-state-*.json", "preview.json", "archive-preflight.json",
                "sealed-inputs/*", "site-attachment-*.json", "site-policy-*.json", "measured-installed-v1.json")
    paths = {path for pattern in patterns for path in folder.glob(pattern)} | set(observer_paths)
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            raise ValueError("invalid evidence file in assignment directory")
        name = path.relative_to(root).as_posix()
        with path.open("rb") as stream:
            sha = sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(chunk)
        pin = sha.hexdigest()
        if campaign["sealed"].setdefault(name, pin) != pin:
            raise ValueError(f"sealed input cannot be replaced: {name}")
    slot["raw"] = {}
    save_record(output, campaign)
    print(digest(output.read_bytes()))


def paper_ensemble_block(root: Path, campaign: dict, block_id: str, destination: Path) -> None:
    """Authorized collection entry for one block of the separate GR4J cohort."""
    from .common_agent_terminal import save_record
    from .study_history import load_definition
    from .study_rq1 import build_ensemble_archive

    study = campaign["workflows"]["ensemble"]
    if study["kind"] != "paper" or not is_archive_ensemble(study):
        raise ValueError("the block operator requires the three-source paper freeze")
    pending = [(block, slot) for block, slot in validate_population(study)
               if slot.get("raw") is None and not slot.get("operator")]
    if not pending or pending[0][0] != block_id:
        raise ValueError("block is not next in the frozen order")
    slots = [slot for block, slot in pending if block == block_id]
    if len(slots) != 4:
        raise ValueError("partially executed block requires operator reconciliation")
    previews = [paper_assignment(root, campaign, "ensemble", slot["id"], preview=True) for slot in slots]
    hosts = previews[0]["hosts"]
    destination.mkdir(mode=0o700)
    held = [slot["id"].partition("/")[0] for slot in slots]
    boundary_id = "gr4j-archive-" + block_id
    if any((root / f"policy-separation-{boundary_id}-{host}.json").exists() for host in hosts):
        raise ValueError("existing site preflight requires operator reconciliation")
    args = dict(policy_boundary_id=boundary_id, policy_held_assignments=held)
    with (destination / "preflight.log").open("xb") as log:
        subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh", "deploy/ansible/policy_separation_preflight_v01.yml",
                        "-e", json.dumps(args)], env=dict(os.environ, AMBIT_ANSIBLE_LIMIT=":".join(hosts)),
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    for host in hosts:
        previous = json.loads(read_pinned(root, f"policy-separation-002-{host}.json",
                                         campaign["sealed"][f"policy-separation-002-{host}.json"]))
        current = json.loads((root / f"policy-separation-{boundary_id}-{host}.json").read_bytes())
        if (current.get("host") != host or current.get("assets") != previous.get("assets") or
                current.get("custody") != {"observer_idle": True, "assignments_fresh": True}):
            raise ValueError(f"{host}: current site assets or custody differ from the qualified configuration")
    for slot in slots:
        identifier = slot["id"]
        run = identifier.partition("/")[0]
        try:
            paper_assignment(root, campaign, "ensemble", identifier, preview=False)
        except subprocess.CalledProcessError:
            # Keep available evidence from the attempted slot and hold the block for reconciliation.
            if (root / run / "agent-records.tar.gz").is_file():
                seal_assignment(root, campaign, "ensemble", identifier, destination / f"after-{run}.json")
            raise
        seal_assignment(root, campaign, "ensemble", identifier, destination / f"after-{run}.json")
    raw = encode(campaign)
    route = Path("docs/ambit/study_routes_regression_v1.json")
    rebuild(json.loads(raw), raw, root, destination / "rebuilt", route_definition=load_definition(
        route, "b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4"))
    save_record(destination / "rq1.json", build_ensemble_archive(destination / "rebuilt/workflows/ensemble"))


def main() -> None:
    if sys.argv[1:2] == ["policy-evidence"]:
        from .study_policy_evidence import replay

        policy = argparse.ArgumentParser(prog="study_campaign policy-evidence")
        policy.add_argument("--release", required=True, type=Path)
        policy.add_argument("--release-sha256", required=True)
        policy.add_argument("--output", required=True, type=Path)
        policy.add_argument("--transfer-measurement", nargs=2, metavar=("PATH", "SHA256"))
        args = policy.parse_args(sys.argv[2:])
        transfer = (Path(args.transfer_measurement[0]), args.transfer_measurement[1]) if args.transfer_measurement else None
        print(json.dumps(replay(args.release, args.release_sha256, args.output, transfer_product=transfer), sort_keys=True))
        return
    if sys.argv[1:2] == ["propagation"]:
        from .study_propagation import replay
        propagation = argparse.ArgumentParser(prog="study_campaign propagation")
        propagation.add_argument("--contract", required=True, type=Path)
        propagation.add_argument("--output", required=True, type=Path)
        args = propagation.parse_args(sys.argv[2:])
        print(json.dumps(replay(args.contract, args.output), sort_keys=True))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("rebuild", "qualify", "paper-preview", "paper-diagnostic", "paper-launch",
                                           "paper-seal", "paper-ensemble-block"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--workflow")
    parser.add_argument("--slot")
    parser.add_argument("--route-definition", type=Path)
    parser.add_argument("--route-definition-sha256")
    parser.add_argument("--withhold", action="append", default=[])
    parser.add_argument("--trajectory-rank-evidence", metavar="STUDY",
                        help="also export rank socket evidence and failed-open pathnames for a combined-observer LAMMPS study")
    args = parser.parse_args()
    root = args.evidence.resolve()
    raw = read_pinned(root, args.manifest.resolve().relative_to(root).as_posix(), args.sha256)
    campaign = checked(json.loads(raw), "ambit.study-campaign/v1")
    if args.trajectory_rank_evidence is not None and args.action != "rebuild":
        parser.error("--trajectory-rank-evidence requires rebuild")
    if (args.route_definition or args.route_definition_sha256 or args.withhold) and args.action != "rebuild":
        parser.error("route analysis options require rebuild")
    if args.action == "rebuild":
        if args.output is None:
            parser.error("rebuild requires --output")
        definition = None
        if args.route_definition or args.route_definition_sha256 or args.withhold:
            from .study_history import load_definition
            if not args.route_definition or not args.route_definition_sha256:
                parser.error("route analysis requires the definition and its SHA-256")
            definition = load_definition(args.route_definition, args.route_definition_sha256)
        rebuild(campaign, raw, root, args.output, route_definition=definition, source_masks=set(args.withhold),
                trajectory_rank_evidence=args.trajectory_rank_evidence)
    elif args.action == "paper-ensemble-block":
        if args.output is None or args.workflow != "ensemble" or root != Path("temp").resolve():
            parser.error("paper-ensemble-block requires ensemble, a fresh output and the trusted evidence directory")
        paper_ensemble_block(root, campaign, args.slot, args.output)
    elif args.action == "paper-seal":
        if args.output is None:
            parser.error("paper-seal requires --output")
        seal_assignment(root, campaign, args.workflow, args.slot, args.output)
    elif args.action.startswith("paper-"):
        kind = campaign["workflows"][args.workflow]["kind"]
        if ((args.action == "paper-diagnostic" and kind != "qualification")
                or (args.action == "paper-launch" and kind != "paper")):
            raise ValueError("launch action and frozen assignment series differ")
        if root != Path("temp").resolve():
            raise ValueError("paper entry uses the trusted evidence directory")
        preview = args.action == "paper-preview"
        if preview and args.slot == "first-block":
            slots = campaign["workflows"][args.workflow]["blocks"][0]["slots"]
            receipt = [paper_assignment(root, campaign, args.workflow, slot["id"], preview=True) for slot in slots]
        else:
            receipt = paper_assignment(root, campaign, args.workflow, args.slot, preview=preview)
        if args.output is not None:
            from .common_agent_terminal import save_record
            save_record(args.output, receipt)
        print(json.dumps(receipt, sort_keys=True))
    else:
        study = campaign["workflows"][args.workflow]
        command = qualification_command(study, args.slot)
        slot = next(s for _, s in validate_population(study) if s["id"] == args.slot)
        if root != Path("temp").resolve():
            raise ValueError("live collection uses the trusted evidence directory")
        run = slot["id"].split("/")[0]
        pin = slot["plan_sha256"]
        is_noaa = study["workflow"] == "NOAA"
        plan_name = "bundle.json" if is_noaa else "plan.json"
        frozen = json.loads(read_pinned(root, f"{run}/{plan_name}", pin))
        binding = frozen if is_noaa else frozen["agent_assignment"]
        interface = frozen.get("adapter_revision") or (frozen.get("system_context") or
                    frozen.get("foreground_contract") or {}).get("version", frozen["schema"])
        if (binding["profile"] != slot["profile"] or interface != study["interface"]
                or frozen.get("purpose") != ("demo" if is_noaa else "agent-qualification")
                or (is_noaa and frozen.get("cases") != ["agent"])):
            raise ValueError("frozen launch plan does not match the operator slot")
        env = os.environ.copy()
        if is_noaa:
            env.update(AMBIT_HERMES_BUNDLE_PIN=pin,
                       AMBIT_HERMES_PYTHON="/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python")
        subprocess.run(command, check=True, env=env)


if __name__ == "__main__":
    main()
