"""Reconcile the job submit, Slurm effective limit and final worker archive."""
import json
from pathlib import Path
import re
import sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parents[1]/'round1/storage'))
from time_limits import matches

observed=json.loads((here/'f23r3limit03.json').read_bytes())['hosts']['white-lion-node1']['job']
for job,expected,path in [('16775',20,'accounting-long.log'),('16776',20,'accounting-long.log'),(observed,4,'final-accounting.log')]:
    rows=re.findall(r'"([0-9]+\|[^"]+)"',(here/path).read_text())
    row,=set(line for line in rows if line.startswith(job+'|') and len(line.split('|'))==9)
    _,effective,submit,start,end,elapsed,state,code,comment=row.split('|')
    receipt=comment.split('ambit-time=')[-1].split(',')
    assert matches(dict(submission_time_limit=receipt,partition='ambit',time_limit_raw=effective),expected),row
    assert (state=='COMPLETED' and code=='0:0') if job!='16776' else state.startswith('CANCELLED')
    print(job,'requested, assigned, ceiling',receipt,'sacct',effective,state,code)
