"""Read-only integrity and reconciliation checks on a Git checkout; optional custody checks."""
import argparse
import csv
import gzip
import hashlib
import json
import tarfile
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parent


def require(condition, label):
    if not condition:
        raise ValueError(label)


def rows(name):
    with (HERE/name).open(newline="") as f:
        return list(csv.DictReader(f))


def load_export(name):
    with gzip.open(HERE/"exports"/(name+".gz"),"rt") as f:
        return json.load(f)


def verify():
    artifacts=rows("ARTIFACT_MANIFEST.csv")
    for artifact in artifacts:
        if artifact["git_export"]:
            with gzip.open(HERE/artifact["git_export"],"rb") as f:
                require(hashlib.file_digest(f,"sha256").hexdigest()==artifact["sha256"],artifact["source_path"])
    trials=rows("COHORT_MANIFEST.csv")
    ids={r["trial_id"]:r for r in trials}
    require(len(ids)==len(trials)==100,"duplicate or missing assignment")
    q=load_export("accounting/rq1.json")
    responses=load_export("accounting/rq2.json")
    delivery=load_export("accounting/rq3.json")
    require(ids.keys()==q["trials"].keys()==delivery["trials"].keys(),"trial set")
    versions=Counter((r["workflow"],r["experiment_version"],r["profile"]) for r in trials)
    require(len(versions)==20 and set(versions.values())=={5},"frozen design")
    occupied=Counter()
    for trial,arm in q["trials"].items():
        r=ids[trial]
        require((r["profile"],r["block"],r["closure"],r["scientific_verdict"])==
                (arm["profile"],arm["block"],arm["state"],arm["science"]),trial)
        occupied[(r["workflow"],r["experiment_version"],r["block"],r["scheduled_order_in_block"])]+=1
        for metric,scope in arm["metrics"].items():
            entries=scope["entries"]
            occurrence_ids=[e["id"] for e in entries]
            require(len(occurrence_ids)==len(set(occurrence_ids)),(trial,metric,"duplicate"))
            total=scope["total"]
            require(sum(e["value"] for e in entries)==scope["subtotal"],(trial,metric,"occurrences"))
            if total is not None:
                require(total==scope["subtotal"],(trial,metric,"exact"))
            split=delivery["trials"][trial]["metrics"][metric]
            require(sum(split["amounts"].values())==scope["subtotal"] and
                    Counter(i for group in split["occurrences"].values() for i in group)==Counter(occurrence_ids),
                    (trial,metric,"attempt partition"))
    require(set(occupied.values())=={1},"assignment order")
    for comparison in q["comparisons"]:
        a,b=[ids[comparison[k]] for k in ("source","destination")]
        for field in ("workflow","block","experiment_version","starting_state","harness_commit","adapter","execution_contract","model"):
            require(a[field]==b[field],(a["trial_id"],b["trial_id"],field))
        for metric, item in comparison["metrics"].items():
            arms=[q["trials"][r["trial_id"]]["metrics"][metric] for r in (a,b)]
            require(item["totals"]==[arm["total"] for arm in arms],(comparison["block"],metric,"totals"))
            require(item["witnessed"]==[arm["subtotal"] for arm in arms],(comparison["block"],metric,"witnessed"))
            if item["delta"] is not None:
                require(comparison["comparable"] and item["delta"]==item["totals"][1]-item["totals"][0],metric)
    switched_dates = {"2023-05-"+day for day in ("01","02","04","05","06","08")}
    historic_sharing = {
        "ensemble-01": ([4], [1,1,1,1]), "ensemble-02": ([1,1,1,1], []),
        "ensemble-03": ([1,1,1,1], [1,1,1,1]), "ensemble-04": ([], [1,1,1,1]),
        "ensemble-05": ([1,1,1,1], [4]),
    }
    for comparison in q["comparisons"]:
        if comparison["pair"] != "A-D":
            continue
        block = comparison["block"]
        if comparison["workflow"] == "noaa":
            label = "project-open → staged-open" if block == "noaa-01" else "project-open → acquire"
            require(set(comparison["members"][label]) == switched_dates, block)
        if comparison["cohort"] == "ensemble-historical":
            for arm, expected in zip(("source","destination"), historic_sharing[block]):
                opens = q["trials"][comparison[arm]]["metrics"]["forcing_opens"]["entries"]
                require(sorted(len(entry["units"]) for entry in opens) == expected, (block,arm))
    for trial,arm in q["trials"].items():
        if arm["workflow"] == "trajectory":
            require(arm["metrics"]["trajectory_opens"]["total"] == 2, trial)
    for cell in delivery["delivery"]:
        slots=[r for r in trials if (r["workflow"],r["experiment_version"],r["profile"])==
               (cell["workflow"],cell["cohort"],cell["profile"])]
        require(len(slots)==cell["assigned"] and sum(r["scientific_verdict"]=="pass" for r in slots)==cell["verified_deliveries"],"delivery denominator")
    for suffix in ("t315","t316"):
        arm=next(v for k,v in q["trials"].items() if k.endswith(suffix+"/agent"))
        require(Counter(e["outcome"] for e in arm["metrics"]["trajectory_attempts"]["entries"])==
                {"success":2,"failed":1},suffix)
    heat=next(c for c in q["comparisons"] if c["block"]=="heat-04" and c["pair"]=="A-D")
    require([heat["metrics"][m]["delta"] for m in ("logical_copy_bytes","jobs","seed_opens","accepted_solve_iterations")]==[33808,1,0,0],"fine-grid example")
    noaa=load_export("workflows/noaa/history/history.json")["trials"]
    for suffix,source,count in (("rm204","staged-open",8),("rm217","acquire",0)):
        t=next(v for k,v in noaa.items() if k.endswith(suffix+"/agent"))
        require(Counter(x["operation"] for x in t["preparation"])=={"copy":6,"acquire":2},suffix)
        j=t["jobs"][0]
        require(len(j["preparation_links"])==count and len(j["use"])==8 and
                all(val==[source] for val in j["use"].values()),suffix)
    print(f"{len(trials)} slots, {len(q['comparisons'])} paired rows, {len(responses['visits'])} decision visits, "
          f"{len(delivery['delivery'])} delivery cells; manifest, occurrence unions, both arms and worked checks passed.")


def raw_noaa():
    manifest=[r for r in rows("COHORT_MANIFEST.csv") if r["workflow"]=="noaa"]
    evidence=[]
    for r in manifest:
        f=Path(r["trial_evidence"])/"agent-records.tar.gz"
        with tarfile.open(f) as archive:
            members=[]
            for member in archive:
                if not member.isfile():
                    continue
                if member.name.endswith("/work/slurm.stderr"):
                    raw=archive.extractfile(member).read()
                    if b"Tunnel connection failed: 403 Forbidden" in raw:
                        members.append(dict(member=member.name,finding="worker tunnel refusal in job stderr"))
                elif r["zero_job_closure"]=="True" and member.name.endswith("/result.json") and "/call-" in member.name:
                    result=json.load(archive.extractfile(member))
                    if result.get("exit_code") and "unexpected oisst input operand" in result.get("output",""):
                        members.append(dict(member=member.name,finding="application-validation rejection before submission"))
        evidence.append(dict(trial=r["trial_id"],archive=str(f),profile=r["profile"],verdict=r["scientific_verdict"],witnesses=members))
    return evidence


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--noaa-job-witnesses",action="store_true",help="emit job-scoped witnesses from custody sources")
    args=p.parse_args()
    if args.noaa_job_witnesses:
        print(json.dumps(raw_noaa(),sort_keys=True,indent=2))
    else:
        verify()
