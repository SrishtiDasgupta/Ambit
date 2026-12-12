"""Compare complete score sets to the accepted Round 1 replay and summarize per job."""
from collections import Counter
import gzip
import json
from pathlib import Path
from src.ambit.isc_campaign_public_operations import public_job_summaries

HERE = Path(__file__).resolve().parent
def read(path):
    return json.loads(path.read_bytes())
def index(rows):
    return {(r['question'],r['view'],json.dumps(r['unit'],separators=(',',':'))):r for r in rows}
def answer(row):
    return {k:row[k] for k in ('label','outcome','value','agreement','reason','truth')} if row else None

def main():
    report, differences = {}, []
    for flow in ('noaa','lammps','gr4j'):
        slot='h-v4-'+flow+'-01'
        packet=read(HERE.parent/'storage'/slot/'packet.json')
        revised=json.loads(gzip.decompress((HERE/(slot+'.json.gz')).read_bytes()))
        old=read(HERE.parent/'storage'/slot/'reader.json')['questions']['rows']
        old=[r for r in old if r['question']!='Q1']+read(HERE.parent/'lammps_review/q1'/(flow+'.json'))['rescored']['rows']
        old_idx, new_idx=index(old), index(revised['questions']['rows'])
        changes=Counter()
        for key in sorted(old_idx.keys()|new_idx.keys()):
            old_row,new_row=old_idx.get(key),new_idx.get(key)
            a,b=answer(old_row),answer(new_row)
            if a!=b:
                action='added' if a is None else 'removed' if b is None else 'changed'
                changes[(key[0],action)]+=1
                differences.append(dict(slot=slot,question=key[0],view=key[1],unit=json.loads(key[2]),before=a,after=b))
        report[slot]=dict(science_pass=packet['task_success'],submitted=packet['jobs_submitted'],
                          operations=revised['operations'],
                          jobs=public_job_summaries(revised['questions']['rows'],revised['bindings']),
                          q1=[{k:r[k] for k in ('unit','view','value','label','reason')} for r in revised['questions']['rows'] if r['question']=='Q1'],
                          changes=[dict(question=q,action=a,rows=n) for (q,a),n in sorted(changes.items())])
        for job,record in report[slot]['jobs'].items():
            for view,questions in record['views'].items():
                failures=questions['Q7'].get('observed failures', {})
                if isinstance(failures.get('value'),list):
                    failures['distinct_descriptions']=len(failures.pop('value'))
                    failures['details']=slot+'.json.gz'
    (HERE/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    (HERE/'score-differences.json.gz').write_bytes(gzip.compress(json.dumps(differences,separators=(',',':')).encode(),mtime=0))
if __name__=='__main__':
    main()
