"""Assemble a frozen study population from pinned workflow operation exports."""

import argparse
import json
from pathlib import Path

from .attributed_operations import checked, digest, encode, publication, ref
from .attributed_analysis import STARTED
from .noaa_campaign_publication import detached_analysis


TRAJECTORY_COMBINED_CAMPAIGN = "isc-policy-trajectory-combined-v1"
ENSEMBLE_ARCHIVE_CAMPAIGN = "isc-policy-ensemble-archive-v1"
ENSEMBLE_ARCHIVE_SERIES = "ens-e(33[1-9]|34[0-9]|350)"


def is_archive_ensemble(study: dict) -> bool:
    from .ensemble_controls import ARCHIVE_ADAPTER
    return (study.get("campaign") == ENSEMBLE_ARCHIVE_CAMPAIGN
            and study.get("workflow") == "gr4j-shared-input/v1" and study.get("interface") == ARCHIVE_ADAPTER)


def is_combined_trajectory(study: dict) -> bool:
    return (study.get("campaign") == TRAJECTORY_COMBINED_CAMPAIGN
            and study.get("workflow") == "lammps-lj-pair-histogram/v1")


def require_paper_blocks(study: dict) -> None:
    if is_combined_trajectory(study):
        if len(study["blocks"]) != 5:
            raise ValueError("combined trajectory campaign requires five frozen blocks")
    elif is_archive_ensemble(study):
        if len(study["blocks"]) != 5:
            raise ValueError("this campaign requires five frozen blocks")
    elif len(study["blocks"]) != 10:
        raise ValueError("paper workflow requires all ten frozen blocks")


def validate_population(plan: dict) -> list[tuple[str, dict]]:
    checked(plan,"ambit.study-population/v1")
    if not all(isinstance(plan.get(k),str) and plan[k] for k in ("workflow","campaign","interface")):
        raise ValueError("missing study identity")
    blocks = plan["blocks"]
    if not blocks or len({block["id"] for block in blocks})!=len(blocks):
        raise ValueError("missing or duplicate study block")
    rows = []
    for block in blocks:
        slots = block["slots"]
        if sorted(slot["profile"] for slot in slots)!=list("ABCD"):
            raise ValueError("block must contain one assignment per profile")
        rows.extend((block["id"],slot) for slot in slots)
    if len({slot["id"] for _,slot in rows})!=len(rows):
        raise ValueError("duplicate study assignment")
    return rows


def read_pinned(root: Path, name: str, expected: str) -> bytes:
    path=(root/name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root):
        raise ValueError("study source escapes evidence root")
    raw=path.read_bytes()
    if digest(raw)!=expected:
        raise ValueError(f"study source digest differs: {name}")
    return raw


def completion(trials: dict[str, dict]) -> dict:
    profiles = {}
    for profile in "ABCD":
        assigned = {key: row for key, row in sorted(trials.items()) if row["profile"] == profile}
        states: dict[str, list[str]] = {}
        science: dict[str, list[str]] = {}
        for key, row in assigned.items():
            states.setdefault(row["state"], []).append(key)
            science.setdefault(row["science"], []).append(key)
        started = sum(len(states.get(state, [])) for state in STARTED)
        profiles[profile] = dict(assigned=len(assigned), started=started, closed=len(states.get("closed", [])),
                                 states=states, science=science,
                                 accepted_jobs={key: row.get("accepted_jobs", {}) for key,row in assigned.items()},
                                 provider={key: row.get("provider", {}).get("state", "unknown") for key,row in assigned.items()})
    return profiles


def validate_trial(exported: dict, assigned: dict) -> None:
    for field in ("id", "profile", "controller", "workload", "start"):
        if exported.get(field) != assigned[field]:
            raise ValueError(f"workflow table does not describe the frozen assignment: {field}")
    if exported.get("interface") != assigned["interface"]:
        raise ValueError("cannot pool incompatible interfaces")


def assemble(manifest: Path, manifest_pin: str, evidence: Path, destination: Path) -> None:
    evidence=evidence.resolve()
    raw=manifest.read_bytes()
    if digest(raw)!=manifest_pin or not manifest.resolve().is_relative_to(evidence):
        raise ValueError("study manifest differs from the reviewed evidence root or digest")
    plan=json.loads(raw)
    population=validate_population(plan)
    if plan.get("kind") == "paper":
        require_paper_blocks(plan)
    spec=plan["specification"]
    spec_raw=read_pinned(evidence,spec["path"],spec["sha256"])
    manifest_name=manifest.resolve().relative_to(evidence).as_posix()
    sources={manifest_name:manifest_pin,spec["path"]:spec["sha256"]}
    trials,rows={},{}
    for block,slot in population:
        key=slot["id"]
        base=dict(id=key,profile=slot["profile"],campaign=plan["campaign"],block=block,
                  interface=plan["interface"],workload=plan["workflow"],group="comparison",
                  controller="agent",start=plan["starting_state"],population="assigned-study")
        loc=slot.get("operations")
        if loc is None:
            trial=dict(base,state="pending",science="unknown",coverage={},job_verdicts={},
                       sources=[ref(manifest_name)])
            disposition=slot.get("operator")
            if disposition:
                receipt=json.loads(read_pinned(evidence,disposition["path"],disposition["sha256"]))
                if receipt.get("id")!=key or receipt.get("state") not in ("unstarted","unresolved-start","open"):
                    raise ValueError("operator disposition does not match the scheduled slot")
                if receipt["state"]=="unstarted" and not receipt.get("reason"):
                    raise ValueError("unstarted operator disposition requires a reason")
                trial.update(state=receipt["state"],reason=receipt.get("reason"))
                trial["sources"].append(ref(disposition["path"]))
                sources[disposition["path"]]=disposition["sha256"]
            trials[key]=trial
            continue
        sealed=read_pinned(evidence,loc["manifest"],loc["sha256"])
        exported=checked(json.loads(sealed),"ambit.attributed-operations/v1")
        if exported["measurement_sha256"]!=spec["sha256"]:
            raise ValueError("workflow table used another measurement specification")
        table_trial=exported["trials"][key]
        validate_trial(table_trial, base)
        source_names={}
        for name,pin in exported.get("sources",{}).items():
            path=(Path(loc.get("source_prefix",""))/name).as_posix()
            if path not in sources:
                read_pinned(evidence,path,pin)
            elif sources[path]!=pin:
                raise ValueError("conflicting source digest in study evidence")
            sources[path]=pin
            source_names[name]=path
        def anchored(references: list[dict]) -> list[dict]:
            return [dict(r,source=source_names[r["source"]]) for r in references]
        raw_operations=read_pinned(evidence,str(Path(loc["manifest"]).with_name("operations.jsonl")),
                                   exported["operations_sha256"])
        trial=dict(table_trial,**base)
        trial["accepted_jobs"] = {}
        trial["sources"]=anchored(trial["sources"])+[ref(manifest_name),ref(loc["manifest"])]
        for coverage in trial["coverage"].values():
            coverage["sources"]=anchored(coverage["sources"])
        if loc.get("recount"):
            receipt = loc["recount"]
            report = json.loads(read_pinned(evidence, receipt["path"], receipt["sha256"]))
            case = receipt["case"]
            historical = receipt.get("historical_noaa")
            check = (report if historical else report["checks"]).get(case, {})
            disagreements = check.get("disagreements", {})
            if disagreements:
                sources[receipt["path"]] = receipt["sha256"]
                pointer = ("" if historical else "/checks") + "/" + case.replace("~", "~0").replace("/", "~1")
                trial["measurement_disagreements"] = {
                    name: dict(comparison, reason="independent recount disagrees",
                               sources=[ref(receipt["path"], f"{pointer}/disagreements/{name}")])
                    for name, comparison in disagreements.items()
                }
        if loc.get("policy"):
            policy = loc["policy"]
            references = policy["sources"] + [source for job in policy["jobs"].values() for source in job["sources"]]
            for source in references:
                name = source["source"]
                if name not in sources:
                    sources[name] = digest((evidence / name).read_bytes())
            trial["sources"].extend(references)
            trial.update(policy_status=policy["status"],
                         policy_valid={"verified": True, "no_workers": None}.get(policy["status"], False),
                         policy_evidence=policy)
        if loc.get("provider"):
            provider = loc["provider"]
            name = provider["archive"]
            trial["provider"] = {key: provider[key] for key in ("state", "error")}
            sources.setdefault(name, digest((evidence / name).read_bytes()))
            trial["sources"].append(ref(name, member=provider["member"]))
        sources[loc["manifest"]]=loc["sha256"]
        for line in raw_operations.splitlines():
            operation=json.loads(line)
            if operation["trial"]!=key:
                continue
            identifier=operation["id"]
            if identifier in rows or identifier!=digest(encode([key,operation["identity"]])):
                raise ValueError("duplicate or invalid study occurrence")
            operation["sources"]=anchored(operation["sources"])
            if operation["stage"] == "scheduler" and operation["operation"] == "accept":
                trial["accepted_jobs"][operation["job"]] = operation.get("scheduler_state")
            rows[identifier]=operation
        trials[key]=trial
    with publication(destination) as target:
        table=target/"table"
        table.mkdir()
        operations=b"".join(encode(rows[k]) for k in sorted(rows))
        summary=encode(dict(schema="ambit.attributed-operations/v1",trials=trials,rows=len(rows),
                            sources=sources,operations_sha256=digest(operations),measurement_sha256=spec["sha256"],
                            study_manifest_sha256=manifest_pin))
        (table/"operations.jsonl").write_bytes(operations)
        (table/"manifest.json").write_bytes(summary)
        (table/"manifest.sha256").write_text(digest(summary)+"\n")
        (target/"measurement-spec.json").write_bytes(spec_raw)
        detached_analysis(evidence,target,target/"measurement-spec.json")
        analysis=json.loads((target/"analysis/analysis.json").read_bytes())
        cells=[]
        for contrast in analysis["contrasts"]:
            measurement=contrast["measurement"]
            for pair,value in contrast["deltas"].items():
                contributions=[]
                for profile in pair.split("-"):
                    for identifier in contrast["profiles"][profile]["assignments"]:
                        measured=analysis["trials"][identifier][measurement]
                        contribution=dict(slot=identifier,profile=profile,rows=measured["row_ids"],
                                          coverage=measured["coverage"])
                        if "policy_evidence" in trials[identifier]:
                            contribution["policy"] = trials[identifier]["policy_evidence"]
                        contributions.append(contribution)
                cells.append(dict(measurement=measurement,blocks=contrast["blocks"],pair=pair,
                                  effect=value,contributions=contributions))
        (target/"figure-data.json").write_bytes(encode(dict(schema="ambit.study-figure-data/v1",
            measurement_sha256=spec["sha256"],table_sha256=digest(summary),cells=cells)))
        (target/"completion.json").write_bytes(encode(dict(schema="ambit.study-completion/v1",
            table_sha256=digest(summary),profiles=completion(trials))))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("pin")
    parser.add_argument("--evidence",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    assemble(args.manifest,args.pin,args.evidence,args.output)
