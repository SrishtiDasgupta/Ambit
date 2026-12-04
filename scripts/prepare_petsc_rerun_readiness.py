"""Verify the frozen PETSc schedule and installed observer pins without dispatch."""

import argparse
import json
from pathlib import Path
import re

from src.ambit.attributed_operations import digest, encode
from src.ambit.common_agent_terminal import save_record
from src.ambit.study_population import read_pinned
from src.ambit.study_release import ORDERS, assignment_binding


def verify(schedule_path: Path, evidence: Path, site_path: Path) -> dict:
    evidence = evidence.resolve()
    schedule_raw = schedule_path.read_bytes()
    schedule = json.loads(schedule_raw)
    desired = ORDERS["heat"].split()[:5]
    blocks = schedule["blocks"]
    if ["".join(s["profile"] for s in b["slots"]) for b in blocks] != desired:
        raise ValueError("the proposed allocation order differs from the frozen design")
    slots = [slot for b in blocks for slot in b["slots"]]
    ids = [f"ambit-worker-profiles-heat-sh{n}/agent" for n in range(321, 341)]
    if [s["assignment"] for s in slots] != ids or any(
        [s["position"] for s in block["slots"]] != [1, 2, 3, 4] for block in blocks
    ):
        raise ValueError("the fresh assignment IDs or positions differ")
    if any((evidence / key.partition("/")[0]).exists() for key in ids):
        raise ValueError("a proposed assignment already has a controller directory")
    refs = {}
    for profile, row in schedule["reference_plans"].items():
        plan = json.loads(read_pinned(evidence, row["plan"], row["plan_sha256"]))
        measures = assignment_binding(plan, False)
        if (measures["profile"] != profile or any(measures[k] != row[k] for k in ("prompt_sha256", "inventory_sha256"))
                or plan["scientific"]["seed"]["sha256"] != schedule["seed_sha256"]
                or plan["scientific"]["numerical_contract"] != schedule["numerical_contract"]
                or plan["model"] != schedule["agent_model"] or plan["hermes_commit"] != schedule["harness_commit"]
                or measures["terminal"]["version"] != schedule["agent_interface"]
                or plan["deadline_seconds"] != schedule["deadline_seconds"] or plan["stage"] != schedule["observer_stage"]
                or plan["play_sha256"] != digest(Path("deploy/ansible/seeded_heat_trial.yml").read_bytes())):
            raise ValueError(f"{profile}: frozen experiment or launch play differs")
        refs[profile] = dict(plan_sha256=row["plan_sha256"], scientific_sha256=digest(encode(plan["scientific"])),
                             binding=measures)
    if set(refs) != set("ABCD") or {r["scientific_sha256"] for r in refs.values()} != {
            schedule["scientific_configuration_sha256"]}:
        raise ValueError("the archived scientific configurations differ")

    site_raw = site_path.read_bytes()
    site = json.loads(site_raw)
    hosts = {}
    for current in site["hosts"]:
        host = current["host"]
        if not re.fullmatch(r"white-lion-(?:login|node[4-7])", host) or host in hosts:
            raise ValueError("unexpected host in site receipt")
        stage_file = evidence / f"{schedule['observer_stage']}-{host}.json"
        stage = json.loads(stage_file.read_bytes())
        if (current["release"] != [stage["release_id"]] or current["runtime_sha256"] != stage["artifacts"]["runtime.pyz"]
                or current["owner_present"] or current["receiver_present"]):
            raise ValueError(f"{host}: installed observer identity or custody differs")
        hosts[host] = dict(release=stage["release_id"], runtime_sha256=current["runtime_sha256"],
                           observer_idle=True, local_available_bytes=current["available_bytes"]["/var/lib/ambit"],
                           stage_receipt_sha256=digest(stage_file.read_bytes()))
    if site["scheduler_snapshot"] or set(hosts) != set(refs["A"]["binding"]["hosts"]):
        raise ValueError("hosts or observed scheduler activity differ")
    return dict(schema="ambit.petsc-rerun-readiness/v1", status="provider reservation unverified",
                schedule_sha256=digest(schedule_raw), site_receipt_sha256=digest(site_raw),
                planned_assignments=len(ids), local_trial_directories_present=0, provider_reservation_verified=False,
                queue_empty_at_preflight=True, hosts=hosts, reference_plans=refs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("site_receipt", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    result = verify(Path("output/petsc_independent_review/RERUN_ASSIGNMENTS.json"), Path("temp"), args.site_receipt)
    save_record(args.destination, result)
