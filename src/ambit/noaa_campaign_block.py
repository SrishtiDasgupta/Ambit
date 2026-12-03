"""Validate the frozen NOAA schedule and classify evidence-backed slot states."""

from hashlib import sha256
import json
from pathlib import Path
import re

CAMPAIGN_ORDERS = ("BACD", "ABDC", "DCAB", "CDBA", "DBAC",
                   "CABD", "ACDB", "BDCA", "DBCA", "BADC")
CAMPAIGN_ID = "noaa-hermes-v03"


def assignments(block: int) -> list[dict[str, str]]:
    if type(block) is not int or not 1 <= block <= len(CAMPAIGN_ORDERS):
        raise ValueError("NOAA block must be between 1 and 10")
    return [dict(profile=profile, run_id=f"ambit-worker-profiles-noaa-rm{number:03d}")
            for number, profile in enumerate(CAMPAIGN_ORDERS[block - 1], 5 + 4 * (block - 1))]


def check_block(raw: bytes, name: str, pin: str) -> dict:
    if sha256(raw).hexdigest() != pin:
        raise ValueError("campaign manifest digest differs")
    plan = json.loads(raw)
    block = plan.get("campaign_block")
    if (plan.get("schema") != "ambit.hermes-campaign/v0.3"
            or plan.get("assignments") != assignments(block)
            or name != f"{CAMPAIGN_ID}-campaign-block-{block:03d}.json"):
        raise ValueError("campaign block identity or assignment order differs")
    return plan


def load_block(path: Path, pin: str, run: str | None = None, profile: str | None = None,
               *, fresh: bool = False) -> dict:
    plan = check_block(path.read_bytes(), path.name, pin)
    if run is not None and dict(run_id=run, profile=profile) not in plan["assignments"]:
        raise ValueError("assignment differs from frozen block")
    if fresh and run is not None:
        target = path.parent / run
        if target.exists() or target.is_symlink():
            raise ValueError("campaign run already exists")
    return plan


def slot_state(has_launch: bool, pre_start_refusal: bool, started: bool, ended: bool,
               uncertain_submission: bool) -> str:
    if started:
        return "uncertain" if uncertain_submission else "closed" if ended else "open"
    if pre_start_refusal:
        return "unstarted"
    return "unresolved-start" if has_launch else "pending"


def pre_start_declined(log: bytes, bundle: dict, closure: dict[str, dict]) -> bool:
    """Recognize the retained historical plan-name refusal and exact restored hooks."""
    tasks = re.findall(rb"^TASK \[([^\]]+)\]", log, re.MULTILINE)
    expected = bundle["observer_target"]["hosts"]
    session = "obs-live-" + bundle["run_id"].removeprefix("ambit-")
    return (
        tasks == [b"Match the exact study and the login scope to the frozen play inputs"]
        and b"bundle.campaign_plan_file is not defined or bundle.campaign_plan_file is match(" in log
        and b'"evaluated_to": false' in log
        and b"fatal: [white-lion-login]: FAILED!" in log
        and set(closure) == set(expected)
        and all(
            receipt.get("host") == host
            and receipt.get("session") == session
            and receipt.get("selected_release") == expected[host]["previous_release"]
            and receipt.get("owner_exists") is False
            and receipt.get("socket_exists") is False
            for host, receipt in closure.items()
        )
    )
