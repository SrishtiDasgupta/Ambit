"""Write native unit results for each cohort, including explicit eligibility counters."""
from collections import Counter
import gzip
import json
from pathlib import Path
from src.ambit.isc_campaign_v4_analysis import VIEWS, SCORED_QUESTIONS, score, describe_retries

OUT = Path(__file__).parent
ACCT = {r[0]:dict(submit=r[1],start=r[2],end=r[3],state=r[4],exit_code=r[5])
        for r in (line.split("|") for line in (OUT/"accounting.psv").read_text().splitlines())}

def collect(slot, units, jobs, ops):
    counts = {q:{v:Counter() for v in VIEWS} for q in SCORED_QUESTIONS}
    directory = OUT/"units"
    directory.mkdir(exist_ok=True)
    with gzip.open(directory/(slot+".jsonl.gz"), "wt") as stream:
        for unit in units:
            q = unit["question"]
            rows = score([unit],questions=(q,))["rows"]
            for row in rows:
                counts[q][row["view"]][row["outcome"]]+=1
            stream.write(json.dumps(dict(unit=unit,results={r["view"]:r["outcome"] for r in rows}),
                                    separators=(",",":"))+"\n")
    retries=describe_retries(jobs,ops,[])
    result=dict(counts=counts,q8=dict(scored=False,attempts=[{k:j.get(k) for k in ("job","recipe","state","science","failed")}
                   for j in jobs],failed_job_followups=retries))
    (directory/(slot+".summary.json")).write_text(json.dumps(result,indent=1)+"\n")
