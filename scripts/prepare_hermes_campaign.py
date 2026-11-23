"""Freeze a fresh four-profile NOAA block against the passed native demonstration."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile


CONTROLS = ["lost-reply", "missing", "worker-fetch", "login-fetch"]
ROOT = Path(__file__).resolve().parents[1] / "temp"
PLAN = ROOT / "noaa-hermes-first-block-001.json"
ORDERS = ("ABDC", "BCAD", "CDBA", "DACB")


def freeze_inputs(controls: Path, demonstration: Path, *, block: int = 1) -> tuple[dict, dict]:
    first = 101 + 4 * (block - 1)
    if block < 1 or first + 3 > 999:
        raise ValueError("block does not fit the three-digit qualification run IDs")
    fixed_bytes, model_bytes = controls.read_bytes(), demonstration.read_bytes()
    fixed, model = json.loads(fixed_bytes), json.loads(model_bytes)
    bundle_bytes = demonstration.with_name("bundle.json").read_bytes()
    bundle = json.loads(bundle_bytes)
    schema = "ambit.hermes-qualification-replay/v0.2"
    if not (fixed["schema"] == model["schema"] == schema and fixed["passed"] is True and model["passed"] is True
            and fixed["controls"] == CONTROLS and fixed["checks"].get("fixed-pair") and len(fixed["jobs"]) == 2
            and model["controls"] == bundle["cases"] == ["agent"] and model["checks"].get("model-science")
            and model["jobs"] and bundle["profile"] == "A"
            and model["bundle_sha256"] == sha256(bundle_bytes).hexdigest()
            and bundle["fixed_control_sha256"] == sha256(fixed_bytes).hexdigest()
            and bundle["fixed_interface"] == fixed["interface"] == model["interface"]
            and all(bundle[k] == model[k] == fixed[k] for k in ("source_pins", "fixture_pins", "deployment_pins"))):
        raise ValueError("controls and model demonstration must pass under one verified interface")
    order = [dict(run_id=f"ambit-worker-profiles-noaa-ha{i}", profile=p)
             for i, p in enumerate(ORDERS[(block - 1) % len(ORDERS)], first)]
    plan = dict(schema="ambit.hermes-noaa-first-block/v0.1", assignments=order,
                demonstration_run_id=bundle["run_id"],
                controls_sha256=sha256(fixed_bytes).hexdigest(), demonstration_sha256=sha256(model_bytes).hexdigest(),
                demonstration_bundle_sha256=model["bundle_sha256"], interface=model["interface"],
                seconds=1800, replace_failed_trials=False, observed_counts="observed_costs",
                observed_network="observed_network", missing_dates=["2023-05-03","2023-05-07"],
                workload="eight daily OISST area-weighted anomalies", initial_project_objects=6,
                job_resources=dict(nodes=4, ranks=8, ranks_per_node=2, minutes=5),
                hold_on=["unresolved submission", "policy enforcement or observer custody failure"],
                campaign_scope="opening block; retain every assigned trial",
                minimum_fixed_calls=dict(worker=2, login=4))
    if block > 1:
        plan.update(schema="ambit.hermes-noaa-block/v0.1", block=block,
                    campaign_scope="follow-on block; retain every assigned trial")
    return plan, bundle


def publish(path: Path, value: dict) -> str:
    raw = (json.dumps(value, sort_keys=True) + "\n").encode()
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(raw)
        f.flush()
        os.fchmod(f.fileno(), 0o400)
        os.fsync(f.fileno())
        try:
            os.link(f.name, path)
        except FileExistsError:
            if path.read_bytes() != raw:
                raise ValueError("an existing assignment has different frozen inputs")
    return sha256(raw).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("controls", type=Path)
    parser.add_argument("demonstration", type=Path)
    parser.add_argument("--block", type=int, default=1)
    args = parser.parse_args()
    plan, original = freeze_inputs(args.controls, args.demonstration, block=args.block)
    path = PLAN if args.block == 1 else ROOT / f"noaa-hermes-block-{args.block:03d}.json"
    if not path.exists() and any((ROOT / a["run_id"]).exists() for a in plan["assignments"]):
        raise ValueError("an assigned run ID is already used")
    pin = publish(path, plan)
    for row in plan["assignments"]:
        target = ROOT / row["run_id"]
        target.mkdir(mode=0o700, exist_ok=True)
        bundle = dict(original, **row, campaign_plan_sha256=pin)
        if args.block > 1:
            bundle["campaign_plan_file"] = path.name
        print(row["profile"], row["run_id"], publish(target / "bundle.json", bundle))


if __name__ == "__main__":
    main()
