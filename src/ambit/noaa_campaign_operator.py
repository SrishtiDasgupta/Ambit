"""Preview a pinned NOAA block using read-only White Lion receipts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from .common_agent_terminal import save_record
from .noaa_campaign_block import load_block
from .noaa_fixed_b_qualification import HOSTS


def preview(plan_path: Path, pin: str, preflight: str, destination: Path) -> None:
    plan = load_block(plan_path, pin)
    root = plan_path.parent
    records = {}
    pins = {}
    for name in [f"noaa-campaign-preflight-{preflight}-{host}.json" for host in HOSTS] + [
        f"noaa-campaign-hermes-preflight-{preflight}.json"
    ]:
        raw = (root / name).read_bytes()
        pins[name] = sha256(raw).hexdigest()
        records[name] = json.loads(raw)
    hosts = {r["host"]: r for r in records.values() if "host" in r}
    hermes = records[f"noaa-campaign-hermes-preflight-{preflight}.json"]
    ids = [row["run_id"] for row in plan["assignments"]]
    if (set(hosts) != set(HOSTS) or not all(record["checks"] and all(record["checks"].values())
                                            and record["assignments"] == ids for record in hosts.values())
            or any(record["plan_sha256"] != pin for record in records.values())
            or hermes["commit"] != plan["design"]["hermes_commit"]
            or hermes["tools_sha256"] not in plan["design"]["interface"]["tools"] or hermes["terminal_tools"] != 1):
        raise ValueError("live host or Hermes preflight does not match the frozen block")
    sessions = {host: r["predecessor"]["previous_session"] for host, r in hosts.items()}
    control = json.loads((root / "ambit-worker-profiles-noaa-rf007/bundle.json").read_bytes())
    commands = []
    for item in plan["assignments"]:
        command = [sys.executable, "-B", "scripts/prepare_hermes_revision.py", item["run_id"], "campaign", item["profile"],
                   "--qualification", str(root / "ambit-worker-profiles-noaa-ra001/qualification-v03.json"),
                   "--previous-stage", control["previous_stage"], "--previous-session", sessions[HOSTS[0]],
                   "--previous-sessions", json.dumps(sessions), "--target-stage", control["stage"],
                   "--campaign-plan", str(plan_path), "--campaign-plan-sha256", pin,
                   "--campaign-control", control["run_id"], "--preview"]
        result = json.loads(subprocess.check_output(command, text=True))
        if any(result["observer_target"]["hosts"][host] != r["predecessor"] for host, r in hosts.items()):
            raise ValueError("preview differs from installed predecessor pins")
        commands.append(dict(assignment=item, preview=result))
    save_record(destination, dict(schema="ambit.noaa-campaign-preview/v1", manifest_sha256=pin,
                                  host_and_hermes_receipts=pins, assignments=commands,
                                  mode="preview", provider_requests=0, submissions=0, observer_activations=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("pin")
    parser.add_argument("preflight")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    preview(args.manifest, args.pin, args.preflight, args.output)
