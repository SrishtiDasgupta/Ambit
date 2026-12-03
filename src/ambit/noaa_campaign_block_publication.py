"""Publish and independently check an entire frozen NOAA assignment population."""

import argparse
from collections import Counter
import json
from pathlib import Path

from .attributed_operations import DEFAULT_SPEC, encode, export, publication
from .hermes_revision_replay import ordered_calls
from .hermes_science_replay import _ordinary
from .noaa_campaign_block import CAMPAIGN_ID, load_block, pre_start_declined
from .noaa_campaign_publication import detached_analysis, pin, raw_network, read
from .noaa_campaign_result import check_job
from .noaa_fixed_b_qualification import HOSTS
from .noaa_fixed_b_result import login_receipts

HISTORICAL_RECEIPTS = {
    "ambit-worker-profiles-noaa-rm007": {"replay":"campaign-result-v1-accounting.json"},
    "ambit-worker-profiles-noaa-rm008": {"connection_audit":"verification-002/audit.json"},
}


def selection_for(manifest: Path, plan: dict, overrides: dict[str, dict]) -> dict:
    if overrides and (plan["campaign_block"] != 1 or any(HISTORICAL_RECEIPTS.get(k)!=v for k,v in overrides.items())):
        raise ValueError("replay overrides are limited to the retained opening block")
    root = manifest.parent
    sources = {manifest.name}
    groups = []
    for index, assigned in enumerate(plan["assignments"]):
        run = assigned["run_id"]
        group = dict(adapter="noaa-campaign-slot/v1", campaign=manifest.name, campaign_id=CAMPAIGN_ID,
                     block=f'NOAA-{plan["campaign_block"]:02d}', slot=index, group="comparison", archives={})
        bundle = f"{run}/bundle.json"
        archive = f"{run}/agent-records.tar.gz"
        if (root / bundle).is_file():
            group["bundle"] = bundle
            sources.add(bundle)
        if (root / archive).is_file():
            files = overrides.get(run, {})
            if plan["campaign_block"] > 1:
                closure = f"{run}/campaign-closure-v1.json"
                receipt = read(root / closure)
                expected = {"replay":"campaign-result-v1.json","connection_audit":"closure-analysis-v1/audit.json"}
                if (receipt.get("schema")!="ambit.noaa-campaign-closure/v1" or receipt.get("run_id")!=run
                        or receipt.get("manifest_sha256")!=pin(manifest)
                        or receipt.get("selection")!=expected
                        or any(pin(root/run/path)!=digest for path,digest in receipt["sources"].items())
                        or not set(expected.values())<=receipt["sources"].keys()):
                    raise ValueError("campaign closure evidence differs from its frozen selection")
                files=expected
                group["closure_receipt"]=closure
                sources.add(closure)
            replay = f'{run}/{files.get("replay", "campaign-result-v1.json")}'
            group.update(replay=replay, archives={"agent": archive})
            sources.update((archive, replay))
            if "connection_audit" in files:
                group["connection_audit"] = f'{run}/{files["connection_audit"]}'
                sources.add(group["connection_audit"])
        else:
            launch = f"{run}/agent-play.log"
            closure = {host: f"{run}/final-state-{host}.json" for host in HOSTS}
            if (root / launch).is_file() and "bundle" in group:
                group.update(launch=launch, closure={h: p for h, p in closure.items() if (root / p).is_file()})
                sources.update([launch, *group["closure"].values()])
        groups.append(group)
    return dict(schema="ambit.operation-selection/v1", groups=groups,
                sources={name: pin(root / name) for name in sorted(sources)})


def recount(root: Path, plan: dict, groups: list[dict], table: dict, rows: list[dict], *,
            contain_disagreements: bool = False) -> dict:
    result = {}
    for assigned, group in zip(plan["assignments"], groups, strict=True):
        run = assigned["run_id"]
        key = f"{run}/agent"
        published = table["trials"][key]
        row = dict(profile=assigned["profile"], started=False, accepted=[], verdicts={}, copy_count=0)
        disagreements = {}
        def compare(measures, observed, published, message):
            if observed != published:
                if not contain_disagreements:
                    raise ValueError(message)
                disagreements.update({measure: dict(independent=observed, exported=published)
                                      for measure in measures})
        if "replay" in group:
            _, members = _ordinary(root / run, "agent", allow_incomplete=True)
            row["started"] = "journal/trial-begin.json" in members or any(
                name.startswith("journal/provider-") and name.endswith("/request.json") for name in members)
            calls = ordered_calls(members)
            row["accepted"] = sorted({json.loads(raw)["job_id"] for name, raw in members.items()
                                      if name.endswith("/slurm/accepted.json")})
            case = read(root / group["replay"])["cases"]["agent"]
            raw = raw_network(root / run, read(root / group["bundle"]), case, members)
            for identifier in row["accepted"]:
                call, = [c for c in calls if c.get("job_id") == identifier]
                job, = [j for j in case["jobs"] if j["job_id"] == identifier]
                outcome = check_job(job, call, members)["passed"]
                row["verdicts"][identifier] = {True: "pass", False: "fail", None: "unknown"}[outcome]
            row["copy_count"] = sum(
                c.get("argv") and c["argv"][0] == "cp" and c.get("exit_code") == 0 and c["outcome"] == "executed"
                and c["source"] + "staged-object.json" in members
                for call in calls for c in call["components"])
            own = [op for op in rows if op["trial"] == key]
            compare(("logical_copy_bytes",), row["copy_count"],
                    sum(op["operation"] == "copy" and op["outcome"] == "success" for op in own),
                    f"{key} detached copies differ from the committed stage receipts")
            by_stage = {"policy-probe": "policy_probe", "workload": "science_network"}
            for stage, field in by_stage.items():
                observed = sorted((r["host"], s["connection_record"]) for r in raw["ranks"] for s in r["sockets"][field])
                detached = sorted((r["process"]["host"], r["order"]) for r in own
                                  if r["operation"] == "proxy-connect" and r["stage"] == stage)
                compare(("probe_sockets" if field == "policy_probe" else "science_sockets",), observed, detached,
                        f"{key} detached proxy records differ from the direct recount")
                row[field] = len(observed)
            file_rows = [(r["host"], r["rank"], o["record"]) for r in raw["ranks"] for o in r["scientific_opens"]
                         if o["matches_worker_view"] and o["inode"] and not o["write"]
                         and o["path"].startswith(("/shared-project/", "/job-inputs/"))]
            published_files = [(r["process"]["host"], r["rank"], r["order"]) for r in own
                               if r["operation"] in ("project-open", "staged-open")]
            compare(("staged_opens",), sorted(file_rows), sorted(published_files),
                    f"{key} detached file records differ from the rank receipts")
            row["files"] = dict(Counter(r["operation"] for r in own if r["operation"] in ("project-open", "staged-open")))
            manifest = json.loads(members["contract/manifest.json"])
            inputs = {item["date"]: item["sha256"] for item in manifest["inputs"]}
            logged = login_receipts(members, dict(case, calls=calls), inputs)
            wanted = []
            for receipt in logged:
                base = receipt["source_member"].removesuffix("transfer-intent.json")
                if receipt["verified"]:
                    call, = [c for c in calls if base.startswith(c["source"])]
                    wanted.append((call["call_id"],base,receipt["date"],receipt["sha256"],receipt["curl_pid"],
                                   tuple(receipt["connect_ordinals"])))
            indexed = {r["id"]:r for r in own}
            emitted = sorted((r["call"], r["identity"][2], r["item"], r["digest"], r["process"]["pid"],
                              tuple(sorted(indexed[parent]["order"] for parent in r["parents"])))
                             for r in own if r["operation"] == "acquire" and r["context"] == "login")
            compare(("acquisitions", "login_acquisitions"), sorted(wanted), emitted,
                    f"{key} detached login acquisitions differ from independent committed transfer receipts")
            row["login_fetches"] = len(wanted)
            row["login_transfer_receipts"] = logged
            detached_jobs = sorted(r["job"] for r in own if r["operation"] == "accept" and r["stage"] == "scheduler")
            compare(("jobs",), row["accepted"], detached_jobs,
                    f"{key} accepted scheduler receipts differ from the operation table")
        if "launch" in group and not row["started"]:
            closed = {host: read(root / path) for host, path in group["closure"].items()}
            row["confirmed_unstarted"] = pre_start_declined((root / group["launch"]).read_bytes(),
                                                            read(root / group["bundle"]), closed)
        if (published["profile"] != row["profile"] or published["job_verdicts"] != row["verdicts"]
                or (published["state"] in ("closed", "open", "uncertain")) != row["started"]
                or (published["state"] == "unstarted") != row.get("confirmed_unstarted", False)):
            raise ValueError(f"{key} detached slot state or science differs from the recount")
        result[key] = dict(row, disagreements=disagreements) if contain_disagreements else row
    return result


def publish_block(manifest: Path, manifest_pin: str, output: Path, overrides: dict[str, dict], *,
                  contain_disagreements: bool = False) -> None:
    plan = load_block(manifest, manifest_pin)
    with publication(output) as target:
        selection = selection_for(manifest, plan, overrides)
        (target / "selection.json").write_bytes(encode(selection))
        export(target / "selection.json", manifest.parent, target / "table", "full", DEFAULT_SPEC)
        detached_analysis(manifest.parent, target, DEFAULT_SPEC)
        table = read(target / "table/manifest.json")
        rows = [json.loads(line) for line in (target / "table/operations.jsonl").read_bytes().splitlines()]
        independent = recount(manifest.parent, plan, selection["groups"], table, rows,
                              contain_disagreements=contain_disagreements)
        (target / "recount.json").write_bytes(encode(independent))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("pin")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overrides", type=json.loads, default={})
    args = parser.parse_args()
    publish_block(args.manifest, args.pin, args.output, args.overrides)
