"""Cross-check archived workflow checker evidence and scheduler counts, offline."""
import json
from pathlib import Path
from verify import rows, require

result=[]
for r in rows("COHORT_MANIFEST.csv"):
    base=Path(r["trial_evidence"])
    wf=r["workflow"]
    witness={}
    archived=r["scientific_verdict"]
    if r["closure"]=="pending":
        require(not r["accepted_jobs"], r["trial_id"])
        outcome="unstarted"
    elif int(r["accepted_jobs"])==0:
        require(r["zero_job_closure"]=="True" and archived in ("no_submission","unknown"),r["trial_id"])
        outcome="verified no-job closure"
    elif wf=="noaa":
        p=base/"campaign-replay.json"
        jobs=json.loads(p.read_bytes())["cases"]["agent"]["jobs"]
        witness={j["job_id"]:dict(recorded=j["scientific_verdict"].get("scientific_result"),
            independent=j["independent_check"]["passed"], reason=j["independent_check"].get("reason"),
            agreement=j["independent_check"].get("recorded_verdict_agrees")) for j in jobs}
        outcome="pass" if any(j["independent"] for j in witness.values()) else "fail"
    elif wf=="heat":
        p=base/"campaign-replay.json"
        raw=json.loads(p.read_bytes())
        v=raw["verdicts"]
        outcome=v["science"]
        witness=dict(legacy_summary=outcome)
        if outcome=="unknown" and int(r["accepted_jobs"])==1:
            case=raw["outcome"]["cases"][0]
            witness.update(checker_agrees=case.get("checker_agreement"),grid=case.get("grid"),
                           recorded=case.get("online_verdict",{}).get("scientific_result"))
            if witness["checker_agrees"] is True:
                outcome=witness["recorded"]
    else:
        p=base/"campaign-derived/qualification.json"
        c=json.loads(p.read_bytes())["cases"][0]
        witness=dict(science_passed=c["science"]["passed"],jobs=[j["job"] for j in c["jobs"]])
        outcome="pass" if witness["science_passed"] else "fail"
    if witness:
        require(archived==outcome,(r["trial_id"],archived,outcome))
    result.append(dict(trial=r["trial_id"],archived=archived,check=outcome,witness=witness,
                       source=str(p) if witness else r["source_history"]))
print(json.dumps(result,sort_keys=True,indent=2))
