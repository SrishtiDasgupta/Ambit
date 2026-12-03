"""Freeze one non-paper agent qualification from a verified workflow preview."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import re

from .common_agent_terminal import save_record
from .noaa_campaign_publication import pin
from .workflow_agent_preview import CONTROL


WORKFLOWS = {"heat": ("heat-sh", "seeded_heat"), "trajectory": ("traj-t", "trajectory"),
             "ensemble": ("ens-e", "ensemble")}


def bind_archive_snapshot(plan: dict, preview: dict, install: dict, repository: Path) -> None:
    """Bind the public snapshot and tested worker implementation to a fresh diagnostic."""
    from .ensemble_controls import ARCHIVE_ADAPTER, ARCHIVE_CASES, DIRECT, NAME, STAGED, commands_for
    from .ensemble_science import OBJECT, forcing

    snapshot = preview["archive_snapshot"]
    model = (repository / "deploy/ansible/files/ensemble_model.py").read_text()
    payload = preview["input"]["payload"]
    raw = base64.b64decode(payload, validate=True)
    pin = sha256(raw).hexdigest()
    if (preview["workflow"] != "ensemble" or preview["adapter_revision"] != ARCHIVE_ADAPTER
            or model != preview["files"]["contract/ensemble_model.py"]
            or snapshot != dict(url=OBJECT, sha256=pin, bytes=len(raw), converted_sha256=plan["converted_sha256"])
            or preview["input"]["sha256"] != pin
            or sha256(json.dumps(forcing(raw), separators=(",", ":")).encode()).hexdigest() != plan["converted_sha256"]):
        raise ValueError("archive preview differs from the qualified scientific inputs or worker")
    for profile in "ABCD":
        if (install["profiles"][profile].get("prepared_sources") != [DIRECT, STAGED, OBJECT]
                or preview["profiles"][profile]["inventory"]["objects"] != [dict(name=NAME, archive=OBJECT, sha256=pin)]):
            raise ValueError(f"unverified archive input choices in profile {profile}")
    plan.update(forcing=payload, forcing_url=OBJECT, forcing_sha256=pin, forcing_bytes=len(raw),
                archive_snapshot=snapshot)
    plan.pop("exact_archive_probe", None)  # The old operator receipt bound the previous raw object.
    plan["files"]["contract/ensemble_model.py"] = model
    plan["files"]["contract/forcing.json"] = json.dumps(dict(
        forcing_sha256=pin, converted_sha256=plan["converted_sha256"], archive_url=OBJECT))
    plan["assignments"] = [
        dict(id=plan["run_id"] + "/" + case, case=case, profile=profile, groups=groups, source=source,
             commands=commands_for(groups, source), inventory=preview["profiles"][profile]["inventory"],
             prompt=preview["profiles"][profile]["prompt"])
        for case, profile, groups, source in ARCHIVE_CASES]


def bind_measured_execution(plan: dict, root: Path, calibration: str, repository: Path, workflow: str) -> None:
    from .hermes_scheduler_revision import MEASURED_EXECUTION

    if not re.fullmatch(r"[0-9]{3}", calibration):
        raise ValueError("invalid calibration identity")
    submission = root / f"policy-calibration-{calibration}-submission.json"
    transcript = root / f"policy-calibration-{calibration}-stdout"
    receipt = json.loads(submission.read_bytes())
    job = receipt["stdout"].partition(";")[0].strip()
    if receipt["rc"] or not job.isdecimal():
        raise ValueError("calibration was not accepted")
    ranks = 1 if workflow == "ensemble" else 8
    expected = {h for h in plan["hosts"] if h != "white-lion-login"}
    rows = [json.loads(line) for line in transcript.read_text().splitlines() if line.startswith("{")]
    for index, profile in enumerate("ABCD"):
        step = str(index if ranks == 8 else index + 4)
        admitted = [r for r in rows if (r["job"], r["step"], r["profile"]) == (job, step, profile)]
        rank_hosts = {int(r["rank"]): r["host"] for r in admitted}
        placement = {rank: host for rank, host in enumerate(sorted(expected) if ranks == 1 else
                                                           [host for host in sorted(expected) for _ in range(2)])}
        if (len(admitted) != ranks or len(placement) != ranks or rank_hosts != placement
                or not all(r["mount_pass"] is True for r in admitted)):
            raise ValueError("calibration lacks all mounted-profile ranks on the selected placement")
        allow = profile in "AD"
        mode = "noaa-allow" if allow else "noaa-deny"
        archive = {"https_status": 200} if allow else {"error": "<urlopen error Tunnel connection failed: 403 Forbidden>"}
        if any(r.get("mode") != mode or r.get("archive") != archive for r in admitted):
            raise ValueError(f"calibration archive result differs from the assigned mode in profile {profile}")
    inventories = {h: pin(root / f"policy-separation-002-{h}.json") for h in plan["hosts"]}
    plan.update(execution_contract=MEASURED_EXECUTION,
                calibration={"id": calibration, "job": job, "revision": "white-lion-ambit-noaa-v1",
                             "submission_sha256": pin(submission), "transcript_sha256": pin(transcript),
                             "site_inventory_sha256": inventories, "rank_count": ranks})
    files = plan["files"]
    worker = repository / "deploy/ansible/files/common_worker_policy_v04.py"
    files["contract/worker_policy.py"] = worker.read_text()
    modules = {"heat": ("hermes_heat_revision",), "ensemble": ("ensemble_site",),
               "trajectory": ("trajectory_site",), "noaa": ("hermes_noaa_revision",)}[workflow]
    for module in ("hermes_scheduler_revision", "hermes_terminal_revision", "hermes_trial_binding", *modules):
        path = f"src/ambit/{module}.py"
        files[path] = (repository / path).read_text()


def freeze(source: Path, expected: str, profile: str, number: int, closure: str, *, scoped: bool = False,
           measured_calibration: str | None = None) -> Path:
    if not 900 <= number <= 999 or pin(source) != expected:
        raise ValueError("qualification requires a separately numbered diagnostic and exact preview pin")
    root = source.parent
    preview = json.loads(source.read_bytes())
    name = preview["workflow"]
    _, controls, reference = CONTROL[name]
    label, play = WORKFLOWS[name]
    ref = root / reference / "plan.json"
    if pin(ref) != preview["qualification_sha256"]:
        raise ValueError("fixed qualification differs")
    plan = json.loads(ref.read_bytes())
    run = f"ambit-worker-profiles-{label}{number}"
    repository = Path(__file__).resolve().parents[2]
    files = plan["files"].copy()
    revision = preview.get("adapter_revision")
    updated = ("hermes_heat_revision",) if revision and name == "heat" else (
        ("ensemble_site",) if revision and name == "ensemble" else ())
    for module in (controls, "workflow_agent", "hermes_foreground_contract", *updated):
        path = f"src/ambit/{module}.py"
        contents = (repository / path).read_text()
        if contents != preview["files"][path]:
            raise ValueError("agent adapter changed since the platform preview")
        files[path] = contents
    receipt_names = {}
    prior = json.loads((root / closure / "bundle.json").read_bytes())["observer_target"]["hosts"]
    for host, requirements in plan["hosts"].items():
        receipt = source.with_name(source.stem + "-" + host + ".json")
        data = json.loads(receipt.read_bytes())
        if (data["host"]["preview_sha256"] != expected or data["host"]["release"] != requirements["release"]
                or data["host"]["scope"] != requirements["scope"]
                or prior[host]["previous_release"] != requirements["release"]):
            raise ValueError(f"{host} qualification placement differs")
        receipt_names[host] = receipt
        requirements["preflight_sha256"] = pin(receipt)
        if host == "white-lion-login":
            config = data["terminal"]
            if set(config["profiles"]) != set("ABCD") or [config["runtime_sha256"]] != plan["interface"]["runtime"]:
                raise ValueError("installed Hermes preview incomplete")
    assignment = dict(preview["profiles"][profile], id=run + "/agent")
    for row in plan["assignments"]:
        row["id"] = run + "/" + row["case"]
    plan.update(run_id=run, purpose="agent-qualification", agent_assignment=assignment, files=files,
                entry=(repository / f"deploy/ansible/files/{play}_entry.py").read_text(),
                play_sha256=pin(repository / f"deploy/ansible/{play}_trial.yml"),
                qualification_preview_sha256=expected,
                qualification_predecessors={host: prior[host]["previous_session"] for host in plan["hosts"]})
    from .hermes_foreground_contract import VERSION
    if config.get("foreground_contract") != VERSION:
        raise ValueError("installed preview lacks the revised foreground contract")
    plan["foreground_contract"] = {"version": VERSION, "tools_sha256": config["effective_tools_sha256"]}
    if scoped:
        from .workflow_agent import scoped_context
        if ((name not in ("ensemble", "heat") and not measured_calibration)
                or config.get("scoped_context") != scoped_context()):
            raise ValueError("the scoped context requires its installed workflow preview")
        plan["system_context"] = scoped_context()
    if revision:
        if not scoped or config.get("adapter_revision") != revision or not all(
                v.get("command_probe", {}).get("exit_code") == 0 for v in config["profiles"].values()):
            raise ValueError("corrected adapter requires the installed command check for each profile")
        plan["adapter_revision"] = revision
    if "archive_snapshot" in preview:
        if not measured_calibration:
            raise ValueError("GR4J archive diagnostics require measured execution")
        bind_archive_snapshot(plan, preview, config, repository)
    if measured_calibration:
        if not scoped:
            raise ValueError("measured diagnostics require the pinned scoped controller")
        bind_measured_execution(plan, root, measured_calibration, repository, name)
        if "archive_snapshot" in preview and any(
                plan["files"].get(key) != contents for key, contents in preview["files"].items()):
            raise ValueError("measured GR4J runtime differs from its platform preview")
        for row in plan["assignments"]:
            row["prompt"] = preview["profiles"][row["profile"]]["prompt"]
    output = root / run
    output.mkdir(mode=0o700)
    for host, path in receipt_names.items():
        with (output / f"preflight-{host}.json").open("xb") as stream:
            stream.write(path.read_bytes())
    save_record(output / "plan.json", plan)
    save_record(output / "preview.json", {"plan_sha256": pin(output / "plan.json"), "preview_sha256": expected})
    return output / "plan.json"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path)
    parser.add_argument("digest")
    parser.add_argument("profile", choices=list("ABCD"))
    parser.add_argument("number", type=int)
    parser.add_argument("closure")
    parser.add_argument("--scoped-context", action="store_true")
    parser.add_argument("--measured-calibration")
    args = parser.parse_args()
    plan = freeze(args.preview, args.digest, args.profile, args.number, args.closure, scoped=args.scoped_context,
                  measured_calibration=args.measured_calibration)
    print(pin(plan), plan)
