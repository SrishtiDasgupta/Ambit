"""Run only outstanding frozen cohort slots after Stage F qualification."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_attempts import attempt_key, prepare_retry, record, review_attempt
from .isc_scope_campaign_review import slot_diff, summarize

DEST = Path("review/isc27_v4/stage_f")
ASSIGNMENT = "-f1"


def collect_qualification(directory: Path, escape_path: Path, label: str, destination: Path = DEST) -> None:
    captures = {}
    for host in ("white-lion-login", *(f"white-lion-node{i}" for i in range(1, 5))):
        path = directory / f"{label}-{host}.json"
        wrapper = json.loads(path.read_bytes())
        if wrapper["rc"] != 0:
            raise ValueError(f"{host}: qualification capture did not complete")
        captures[host] = dict(json.loads(wrapper["stdout"]), wrapper_sha256=pin(path.read_bytes()))
    controller = captures["white-lion-login"]["controller"]
    chains = [captures[f"white-lion-node{i}"]["decision"] for i in range(1, 4)]
    if chains[2]["chain"] != [controller[role]["job"] for role in ("first", "second", "third")]:
        raise ValueError("three-level native job chain differs")
    if (controller["second"]["container"] is not True or controller["second"]["rank"] != 0
            or controller["second"]["host"] != "white-lion-node1"
            or controller["third"]["host"] != "white-lion-node2"):
        raise ValueError("the rank and container controls did not run as declared")
    if any(not controller[role]["terminal"].endswith("|COMPLETED|0:0")
           for role in ("first", "second", "third")):
        raise ValueError("a positive qualification job failed")
    outside = captures["white-lion-node4"]["decision"]
    if (outside["job"] != captures["white-lion-login"]["outside_job"] or outside["admitted"] or not outside["flagged"]
            or not captures["white-lion-login"]["outside_terminal"].endswith("|FAILED|70:0")):
        raise ValueError("negative qualification outcome differs")
    for host, result in captures.items():
        if host == "white-lion-node4":
            continue
        if not result["terminal"]["capture_lifecycle_complete"] or len(
                result["terminal"]["storage"]["archive_terminal_receipts"]) != 5:
            raise ValueError(f"{host}: qualification archive terminals are incomplete")
    escape_wrapper = json.loads(escape_path.read_bytes())
    escape = json.loads(escape_wrapper["stdout"])
    expected = {"direct": "captured", "other": "excluded", "nohup": "captured", "setsid": "captured",
                "ssh": "flagged-leaving-scope", "systemd-run": "flagged-leaving-scope",
                "cron": "flagged-leaving-scope"}
    observed = {row["method"]: row["status"] for row in escape["verdicts"]}
    if observed != expected:
        raise ValueError(f"the unchanged escape checks differed: {observed}")
    if destination != DEST:
        for edge in chains[1:]:
            if edge["binding"].get("dependency_status") != "cleared by scheduler; matched submission evidence":
                raise ValueError("the canary did not exercise a scheduler-cleared dependency")
    report = dict(qualified=True, captures=captures, escape=escape, escape_sha256=pin(escape_path.read_bytes()),
                  candidate_sha256=pin((destination / "release_candidate.json").read_bytes()))
    (destination / "qualification.json").write_bytes(canonical_bytes(report))


def run_scenarios(root: Path, destination: Path = DEST, assignment: str = ASSIGNMENT) -> None:
    qualification = json.loads((destination / "qualification.json").read_bytes())
    if not qualification["qualified"] or qualification["candidate_sha256"] != pin(
            (destination / "release_candidate.json").read_bytes()):
        raise ValueError("the exact candidate did not pass qualification")
    replay = json.loads((destination / "admission_replay.json").read_bytes())
    if assignment == "-f2" and (len(replay["rows"]) != 20 or replay["rerun_slots"]):
        raise ValueError("admission differed for an unchanged Stage F slot")
    families = ("s3",) if assignment == "-f2" else ("s3", "s4")
    slots = [*replay["rerun_slots"], *(f"{family}-{n:02}" for family in families for n in range(1, 6))]
    live = destination / "live_attempts"
    live.mkdir(exist_ok=True)
    env = dict(os.environ, AMBIT_ANSIBLE_LIMIT="white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4")
    for slot in slots:
        family = slot.split("-")[0]
        if family in ("s1", "s4"):
            play = "isc_scope_s1_qualification.yml"
        else:
            play = "isc_scope_s2_slot.yml"
        reader = f"isc_scope_{'s2' if family == 's2b' else family}_review"
        for attempt in (1, 2):
            key = attempt_key(slot, attempt, assignment)
            if attempt == 2:
                prepare_retry(root, slot, namespace=assignment, destination=live)
            print(f"{key} started", flush=True)
            with (root / f"{key}.log").open("xb") as log:
                run = subprocess.run(["./deploy/ansible/run_white_lion_ansible.sh", f"deploy/ansible/{play}",
                                      "-e", f"isc_slot={key}"], env=env, stdout=log, stderr=subprocess.STDOUT)
            review_attempt(root, slot, attempt, reader, namespace=assignment)
            action = record(root, slot, attempt, run.returncode, destination=live, namespace=assignment)
            print(f"{key} {action}", flush=True)
            report = (root / f"{key}-attempt-review.json").read_bytes()
            (live / f"{key}-report.json").write_bytes(report)
            if action == "accept":
                (root / f"{slot}-review.json").write_bytes(report)
                slot_diff(root, slot)
                break
            if action == "stop":
                raise SystemExit(f"{slot}: stopped at the delivery, admission or outcome gate")
    summarize(root, destination)


if __name__ == "__main__":
    if sys.argv[1] == "qualify":
        collect_qualification(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4],
                              Path(sys.argv[5]) if len(sys.argv) > 5 else DEST)
    elif sys.argv[1] == "f2":
        run_scenarios(Path(sys.argv[2]), Path(sys.argv[3]), "-f2")
    else:
        run_scenarios(Path(sys.argv[1]))
