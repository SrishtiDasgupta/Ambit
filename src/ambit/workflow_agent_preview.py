"""Construct an immutable operator-side preview from a fixed qualification."""

import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from .common_agent_terminal import save_record

CONTROL = {"heat": ("ambit.seeded-heat-fixed/v1", "seeded_heat_controls", "ambit-worker-profiles-heat-sh002"),
           "trajectory": ("ambit.trajectory-fixed/v1", "trajectory_controls", "ambit-worker-profiles-traj-t001"),
           "ensemble": ("ambit.ensemble-fixed/v1", "ensemble_controls", "ambit-worker-profiles-ens-e004")}


ADAPTER_REVISIONS = {"heat": "ambit.seeded-heat-final-grid/v1",
                     "ensemble": "ambit.ensemble-checked-prepare/v1"}


def freeze(workflow: str, root: Path, destination: Path, *, corrected: bool = False,
           archive_snapshot: Path | None = None, archive_sha256: str | None = None) -> None:
    schema, control, run = CONTROL[workflow]
    raw = (root / run / "plan.json").read_bytes()
    plan = json.loads(raw)
    if plan["schema"] != schema or plan["run_id"] != run or plan["deadline_seconds"] != 1800:
        raise ValueError("fixed qualification does not match preview")
    revision = ADAPTER_REVISIONS.get(workflow) if corrected else None
    snapshot = None
    if archive_snapshot is not None or archive_sha256 is not None:
        from .ensemble_controls import ARCHIVE_ADAPTER
        from .ensemble_science import OBJECT, forcing
        if workflow != "ensemble" or archive_snapshot is None or not archive_sha256:
            raise ValueError("the GR4J archive snapshot requires its file and exact digest")
        raw_snapshot = archive_snapshot.read_bytes()
        if sha256(raw_snapshot).hexdigest() != archive_sha256:
            raise ValueError("archive snapshot differs from its declared digest")
        converted = sha256(json.dumps(forcing(raw_snapshot), separators=(",", ":")).encode()).hexdigest()
        if converted != plan["converted_sha256"]:
            raise ValueError("snapshot scientific input differs from the qualified reference")
        snapshot = dict(url=OBJECT, sha256=archive_sha256, bytes=len(raw_snapshot), converted_sha256=converted)
        corrected = True
        revision = ARCHIVE_ADAPTER
    public = {}
    for case in plan["assignments"]:
        profile = case["profile"]
        assignment = dict(id=f"ambit-{workflow}-preview-{profile}", profile=profile,
                          prompt=case["prompt"], inventory=case["inventory"])
        if corrected:
            if workflow not in ADAPTER_REVISIONS:
                raise ValueError("no corrected adapter for workflow")
            if snapshot:
                obj, = assignment["inventory"]["objects"]
                assignment["inventory"] = dict(assignment["inventory"], objects=[
                    dict(obj, archive=snapshot["url"], sha256=snapshot["sha256"])])
            public_terminal = SimpleNamespace(profile=profile, inventory=assignment["inventory"], checked_prepare=True,
                                              archive_input=bool(snapshot))
            if workflow == "heat":
                from .hermes_heat_revision import heat_prompt
                assignment["prompt"] = heat_prompt(public_terminal, final_grid=True)
            else:
                from .ensemble_controls import prompt_for
                assignment["prompt"] = prompt_for(public_terminal)
        if profile in public and public[profile] != assignment:
            raise ValueError("fixed comparisons use inconsistent public profiles")
        public[profile] = assignment
    if set(public) != set("ABCD"):
        raise ValueError("preview lacks a worker profile")
    common = []
    for profile, assignment in public.items():
        instructions, permissions, inventory_text = assignment["prompt"].rsplit("\n",2)
        expected = {"profile":profile, "worker_project_mounted":profile in "AB",
                    "worker_named_archive_allowed":profile in "AD"}
        if json.loads(permissions)!=expected:
            raise ValueError("public prompt does not describe the assigned permissions")
        common.append((instructions,inventory_text,assignment["inventory"]))
    if any(item!=common[0] for item in common[1:]):
        raise ValueError("public prompt or initial inventory changes across worker profiles")
    files = {name: data for name, data in plan["files"].items() if name.startswith("src/") and name.endswith(".py")}
    updated = ("hermes_heat_revision",) if corrected and workflow == "heat" else (
        ("ensemble_site",) if corrected and workflow == "ensemble" else ())
    if snapshot:
        updated += ("hermes_scheduler_revision", "hermes_terminal_revision", "hermes_trial_binding")
    for name in (control, "workflow_agent", "hermes_foreground_contract", *updated):
        files[f"src/ambit/{name}.py"] = Path(__file__).with_name(name + ".py").read_text()
    if workflow == "heat":
        inputs = dict(payload=plan["fixture"]["payload"], sha256=plan["scientific"]["seed"]["sha256"])
    elif workflow == "trajectory":
        inputs = dict(payload=plan["files"]["public/system.data"], sha256=plan["initial_sha256"])
    elif snapshot:
        inputs = dict(payload=base64.b64encode(raw_snapshot).decode(), sha256=archive_sha256)
        workers = Path(__file__).resolve().parents[2] / "deploy/ansible/files"
        files["contract/ensemble_model.py"] = (workers / "ensemble_model.py").read_text()
        files["contract/worker_policy.py"] = (workers / "common_worker_policy_v04.py").read_text()
    else:
        inputs = dict(payload=plan["forcing"], sha256=plan["forcing_sha256"])
    save_record(destination, dict(workflow=workflow, profiles=public, input=inputs, files=files,
                                  qualification_sha256=sha256(raw).hexdigest(), interface=plan["interface"],
                                  python=plan["python"], hosts=plan["hosts"], stage=plan["stage"],
                                  **({"adapter_revision": revision} if revision else {}),
                                  **({"archive_snapshot": snapshot} if snapshot else {})))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", choices=CONTROL)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--corrected", action="store_true")
    parser.add_argument("--archive-snapshot", nargs=2, metavar=("FILE", "SHA256"),
                        help="qualify an operator-supplied GR4J file with the same historical scientific inputs")
    args = parser.parse_args()
    snapshot, expected = args.archive_snapshot or (None, None)
    freeze(args.workflow, Path("temp"), args.destination, corrected=args.corrected,
           archive_snapshot=Path(snapshot) if snapshot else None, archive_sha256=expected)
