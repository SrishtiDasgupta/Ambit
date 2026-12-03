"""Freeze GR4J's separate three-source cohort or validate it on sealed controls."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path

from src.ambit.attributed_operations import digest, encode
from src.ambit.common_agent_terminal import HERMES_COMMIT, save_record
from src.ambit.ensemble_controls import ARCHIVE_ADAPTER, DIRECT, NAME, STAGED, WORKFLOW
from src.ambit.ensemble_publication import publish
from src.ambit.ensemble_science import OBJECT
from src.ambit.noaa_oisst_controller import MODEL, PROVIDER
from src.ambit.study_campaign import paper_assignment, rebuild
from src.ambit.study_population import ENSEMBLE_ARCHIVE_CAMPAIGN, read_pinned
from src.ambit.study_release import HOOK, LAUNCH_PATH, ORDERS, assignment_binding

ROOT = Path("temp").resolve()
QUALIFICATION = "ambit-worker-profiles-ens-e912"
PLAN = "0870ab55c56d6e22771de67903b24d8b1c41ac79c746ce95b83ae911c2c15aa6"
PREVIEW = "ambit-workflow-preview-ensemble-archive-002"
PREVIEW_PIN = "9846216581e3bbc8dad46335cc5e71d8d306a530be2bc5b897fa1f9a886ee15b"
STATION = "gr4j-station.gLWdyj"
STATION_PIN = "bb21fd84cf72a93c3fde958598911de5a1125ea9363596ca922e04aaf0ffc25e"
FIXED = "e34588b628a05215986a6523d88547ee59992af822a25bcbf3265dc324131937"
NATIVE = "0b79e2512344697a9ec0628700877ae4621cad00217d484f05138dd036e327df"
AGENT = "9e8da63ff812f16f372295e0ceaa3d4d627d83b4d48711ebf5df909665ef5ffd"
SPEC = Path("docs/ambit/ensemble_archive_measurements_v1.json")
ROUTE = Path("docs/ambit/study_routes_regression_v1.json")
ROUTE_PIN = "b29c94ccb80310d9587e56d5b8232b81219516958289e0e08ddfb5bd7cd0dff4"
REFERENCE = "ambit-ensemble-fixture-001/private-reference.json"


def load(name: str, pin: str) -> dict:
    return json.loads(read_pinned(ROOT, name, pin))


def certified_plans() -> tuple[dict, dict, dict]:
    plan = load(f"{QUALIFICATION}/plan.json", PLAN)
    preview = load(PREVIEW + ".json", PREVIEW_PIN)
    fixed = load(f"{QUALIFICATION}/fixed-input-check.json", FIXED)
    native = load(f"{QUALIFICATION}/native-input-check.json", NATIVE)
    agent = load(f"{QUALIFICATION}/agent-verified.json", AGENT)
    if (any(r["plan_sha256"] != PLAN for r in (fixed, native, agent)) or
            not (fixed["passed"] and native["passed"] and agent["verdicts"]["science"] == "pass")):
        raise ValueError("the E912 qualification receipts differ")
    if (plan["adapter_revision"] != ARCHIVE_ADAPTER or plan["qualification_preview_sha256"] != PREVIEW_PIN or
            base64.b64decode(plan["forcing"], validate=True) != read_pinned(ROOT, STATION, STATION_PIN) or
            plan["forcing_sha256"] != STATION_PIN or len(plan["assignments"]) != 11):
        raise ValueError("station snapshot or three-source qualification differs")
    read_pinned(ROOT, REFERENCE, plan["reference_sha256"])
    play = Path("deploy/ansible/ensemble_trial.yml")
    entry = Path("deploy/ansible/files/ensemble_entry.py")
    if (plan["play_sha256"] != digest(play.read_bytes()) or plan["entry"] != entry.read_text()
            or plan["files"][HOOK] != Path(HOOK).read_text()):
        raise ValueError("the installed launch inputs differ from E912")
    if any(plan["files"].get(name) != contents for name, contents in preview["files"].items()):
        raise ValueError("qualified runtime differs from installed preview")
    for host, settings in plan["hosts"].items():
        installed = load(f"{QUALIFICATION}/preflight-{host}.json", settings["preflight_sha256"])
        if (installed["host"]["release"], installed["host"]["preview_sha256"]) != (settings["release"], PREVIEW_PIN):
            raise ValueError(f"{host} installation does not match the reviewed release")
        if host == "white-lion-login":
            terminal = installed["terminal"]
            if ([terminal["runtime_sha256"]] != plan["interface"]["runtime"]
                    or terminal["effective_tools_sha256"] != plan["foreground_contract"]["tools_sha256"]
                    or terminal["provider_requests"] or terminal["submissions"]):
                raise ValueError("Hermes runtime or tools differ from the qualified preview")
            for profile, public in preview["profiles"].items():
                row = terminal["profiles"][profile]
                if (set(row["prepared_sources"]) != {DIRECT, STAGED, OBJECT}
                        or row["prompt_sha256"] != digest(public["prompt"].encode())
                        or row["inventory_sha256"] != digest((json.dumps(
                            public["inventory"], ensure_ascii=True, allow_nan=False, sort_keys=True) + "\n").encode())
                        or public["inventory"]["objects"] != [dict(name=NAME, archive=OBJECT, sha256=STATION_PIN)]):
                    raise ValueError(f"profile {profile} does not expose the three qualified sources")
    from src.ambit.hermes_science_replay import _ordinary
    _, members = _ordinary(ROOT / QUALIFICATION, "agent")
    requests = [json.loads(data) for name, data in members.items()
                if name.startswith("journal/provider-") and name.endswith("/request.json")]
    if not requests or any(row["model"] != MODEL for row in requests):
        raise ValueError("recorded model differs from frozen model")
    return plan, preview, agent


def inventory(plan: dict) -> dict:
    files = {REFERENCE: plan["reference_sha256"], STATION: STATION_PIN}
    for ending, key in (("submission.json", "submission_sha256"), ("stdout", "transcript_sha256")):
        calibration = plan["calibration"]
        files[f'policy-calibration-{calibration["id"]}-{ending}'] = calibration[key]
    for host, pin in plan["calibration"]["site_inventory_sha256"].items():
        files[f"policy-separation-002-{host}.json"] = pin
    for name, pin in files.items():
        read_pinned(ROOT, name, pin)
    return files


def manifest(blocks: list, files: dict, spec: dict, *, kind: str) -> dict:
    study = dict(schema="ambit.study-population/v1", kind=kind, campaign=ENSEMBLE_ARCHIVE_CAMPAIGN,
                 workflow=WORKFLOW, interface=ARCHIVE_ADAPTER, starting_state="project-forcing",
                 specification=spec, blocks=blocks)
    return dict(schema="ambit.study-campaign/v1", workflows={"ensemble": study}, sealed=files)


def install_spec(destination: Path, files: dict) -> dict:
    path = destination / SPEC.name
    with path.open("xb") as stream:
        stream.write(SPEC.read_bytes())
    name = path.relative_to(ROOT).as_posix()
    pin = digest(path.read_bytes())
    files[name] = pin
    return dict(path=name, sha256=pin)


def freeze(destination: Path) -> None:
    plan, preview, _ = certified_plans()
    runs = [f"ambit-worker-profiles-ens-e{number}" for number in range(331, 351)]
    folders = [ROOT / run for run in runs]
    if any(folder.exists() or folder.is_symlink() for folder in folders):
        raise ValueError("at least one proposed local trial ID already exists")
    destination.mkdir(mode=0o700)
    files = inventory(plan)
    spec = install_spec(destination, files)
    blocks = []
    order = ORDERS["ensemble"].split()[:5]
    for i, profiles in enumerate(order):
        slots = []
        for j, profile in enumerate(profiles):
            run = runs[4*i+j]
            root = ROOT / run
            assignment = dict(preview["profiles"][profile], id=run + "/agent")
            frozen = dict(plan, run_id=run, launch_path=LAUNCH_PATH, assignments=[], agent_assignment=assignment,
                          model=MODEL, provider=PROVIDER, hermes_commit=HERMES_COMMIT)
            root.mkdir(mode=0o700)
            save_record(root / "plan.json", frozen)
            pin = digest((root / "plan.json").read_bytes())
            save_record(root / "preview.json", dict(plan_sha256=pin, preview_sha256=PREVIEW_PIN))
            for host, settings in plan["hosts"].items():
                name = f"preflight-{host}.json"
                (root / name).write_bytes(read_pinned(ROOT, f"{QUALIFICATION}/{name}", settings["preflight_sha256"]))
            for path in root.iterdir():
                files[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
            slots.append(dict(id=assignment["id"], profile=profile, plan_sha256=pin,
                              preview_sha256=files[f"{run}/preview.json"], binding=assignment_binding(frozen, False)))
        blocks.append(dict(id=f"ensemble-{i+1:02d}", slots=slots))
    value = manifest(blocks, files, spec, kind="paper")
    value["qualification"] = {"run":QUALIFICATION, "plan_sha256":PLAN, "preview_sha256":PREVIEW_PIN,
                              "fixed_sha256":FIXED, "native_sha256":NATIVE, "agent_sha256":AGENT}
    checks = [paper_assignment(ROOT, value, "ensemble", slot["id"], preview=True)
              for block in blocks for slot in block["slots"]]
    if any(row["fixed_cases"] or row["agent_cases"] != ["agent"] or row["provider_calls"] or row["slurm_submissions"]
           for row in checks):
        raise ValueError("dispatch-free paper previews differ from the assigned agent shape")
    save_record(destination / "manifest.json", value)
    save_record(destination / "previews.json", checks)
    raw = (destination/"manifest.json").read_bytes()
    from src.ambit.study_history import load_definition
    rebuild(json.loads(raw), raw, ROOT, destination / "unstarted",
            route_definition=load_definition(ROUTE, ROUTE_PIN))
    from src.ambit.study_rq1 import build_ensemble_archive
    save_record(destination/"unstarted-rq1.json", build_ensemble_archive(destination/"unstarted/workflows/ensemble"))
    print(digest(raw))


def verify(destination: Path) -> None:
    plan, _, previous_agent = certified_plans()
    previous = load(f"{QUALIFICATION}/native-input-check.json", NATIVE)
    destination.mkdir(mode=0o700)
    source = ROOT / QUALIFICATION
    fixed = publish(source, destination / "fixed")
    pilot = publish(source, destination / "pilot", live=True)
    fixed_replay = json.loads((destination / "fixed/qualification.json").read_bytes())["cases"]
    pilot_replay = json.loads((destination / "pilot/qualification.json").read_bytes())["cases"]
    cases = {case["case"]: case for case in fixed_replay + pilot_replay}
    for control in previous["cases"]:
        observed = cases[control["case"]]
        jobs = {job["job"]: job for job in observed["jobs"]}
        if observed["science"] != control["science"] or set(jobs) != {job["job"] for job in control["jobs"]}:
            raise ValueError(f"{control['case']} differs from independently checked science/job population")
        for independent in control["jobs"]:
            job = jobs[independent["job"]]
            if ((job.get("forcing_native") or {}).get("traffic") != independent["traffic"] or
                    sorted(o["record"] for o in job["opens"] if o["verified_backing"] and o["result"] >= 0)
                    != sorted(o["record"] for o in independent["file_opens"])):
                raise ValueError(f"{job['job']} differs from the native qualification report")
    for case in ("a-archive", "d-archive"):
        job, = cases[case]["jobs"]
        body = job["archive_acquisition"]
        totals = fixed["checks"][case]["totals"]
        if (body["members"] != ["m1", "m2", "m3", "m4"] or
                (totals["forcing_proxy_connects"], totals["forcing_archive_acquisitions"],
                 totals["forcing_archive_body_bytes"], totals["members"]) != (1, 1, 5_208_030, 4)):
            raise ValueError(f"archive attribution acceptance differs for {case}")
    for case in ("b-archive", "c-archive"):
        job, = cases[case]["jobs"]
        totals = fixed["checks"][case]["totals"]
        if (job["archive_acquisition"]["state"] != "refused" or
                (totals["forcing_proxy_connects"], totals["forcing_archive_acquisitions"],
                 totals["forcing_archive_body_bytes"], totals["members"]) != (1, 0, 0, 0)):
            raise ValueError(f"refusal acceptance differs for {case}")
    totals = pilot["checks"]["agent"]["totals"]
    if (totals["jobs"], totals["forcing_opens"], totals["members"], previous_agent["verdicts"]["science"]) != (4, 4, 4, "pass"):
        raise ValueError("the E912 free pilot does not reproduce")

    # Use E912 as an explicit qualification slot through the normal campaign rebuild.
    files = inventory(plan)
    spec = install_spec(destination, files)
    for path in [source / "plan.json", *source.glob("agent-*.json"), source / "agent-records.tar.gz",
                 *source.glob("sealed-inputs/*"), *source.glob("final-state-*.json"),
                 *source.glob("observer-check-*.json")]:
        files[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    block = dict(id="ensemble-qualification", slots=[
        dict(id=QUALIFICATION + "/agent", profile="A", plan_sha256=PLAN, raw={}),
        *(dict(id=f"validation-pending-{p}/agent", profile=p) for p in "BCD"),
    ])
    validation = manifest([block], files, spec, kind="qualification")
    save_record(destination / "validation.json", validation)
    from src.ambit.study_history import load_definition
    definition = load_definition(ROUTE, ROUTE_PIN)
    from src.ambit.study_rq1 import build_ensemble_archive
    results = []
    for edition in ("first", "second"):
        raw = (destination / "validation.json").read_bytes()
        rebuild(json.loads(raw), raw, ROOT, destination / edition, route_definition=definition)
        workflow = destination / edition / "workflows/ensemble"
        rq1 = build_ensemble_archive(workflow)
        save_record(workflow / "rq1.json", rq1)
        trial = rq1["trials"][QUALIFICATION + "/agent"]
        if trial["science"] != "pass" or any(trial["units"][member]["roles"] != ["project"] for member in ("m1", "m2", "m3", "m4")):
            raise ValueError("normal campaign analysis failed the project-pilot checks")
        results.append({p.relative_to(workflow).as_posix(): digest(p.read_bytes())
                        for p in workflow.rglob("*") if p.is_file()})
    if results[0] != results[1]:
        raise ValueError("fresh ensemble campaign rebuilds differ")

    historic = ROOT / "ensemble-independent-check-20261126-001/rebuilt"
    history_root = historic / "evidence"
    legacy_raw = read_pinned(history_root, "campaign-lock.json",
                             "d9789ec37b2b08e014273bec43444f42b7432ab59bd08e662116940c14dba891")
    rebuild(json.loads(legacy_raw), legacy_raw, history_root, destination / "historical", route_definition=definition)
    old, new = historic / "workflows/ensemble", destination / "historical/workflows/ensemble"
    comparable = ("table/operations.jsonl", "analysis/analysis.json", "completion.json", "history/history.json")
    legacy = {name: digest((new / name).read_bytes()) for name in comparable}
    if (new / comparable[0]).read_bytes() != (old / comparable[0]).read_bytes():
        raise ValueError("historical operation rows changed")
    contextual = {"worker_image_proxy_connects", "worker_image_proxy_connects_with_transfer",
                  "worker_exit_proxy_connects", "worker_exit_proxy_connects_with_transfer"}
    for name, metadata in (
        ("analysis/analysis.json", ("analyzer_sha256", "manifest_sha256")),
        ("completion.json", ("table_sha256",)),
        ("history/history.json", ("table_sha256",)),
    ):
        before, after = [json.loads((folder / name).read_bytes()) for folder in (old, new)]
        for field in metadata:
            before.pop(field)
            after.pop(field)
        if name == "history/history.json":
            # Later common readers emit empty NOAA-only measures for this older GR4J series.
            for key, trial in after["trials"].items():
                values = trial["resource_measurements"]
                historic_values = before["trials"][key]["resource_measurements"]
                for field in values.keys() - historic_values.keys():
                    if field not in contextual or values[field]["total"] is not None or values[field]["subtotal"]:
                        raise ValueError(f"unexpected historical resource change for {key}")
                    del values[field]
        if before != after:
            raise ValueError(f"historical ensemble result differs: {name}")
    summary = dict(paper_trials_consumed=0, validation_cases=list(cases), fresh_products=results[0],
                   historical_trials=len(json.loads((new / "table/manifest.json").read_bytes())["trials"]),
                   historical_products=legacy, qualification_plan_sha256=PLAN)
    save_record(destination / "receipt.json", summary)
    print(json.dumps({k: v for k, v in summary.items() if not k.endswith("products")}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "verify"))
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    action = freeze if args.action == "freeze" else verify
    action(args.destination.resolve())
