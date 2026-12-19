"""Mechanism-specific natural-trial denominators with stable call and job IDs."""
from collections import Counter,defaultdict
import csv
import json
from pathlib import Path
import shlex
import sys
from natural_sweep import BASE,SLOTS,journal,lines
from sweep import HERE,SUITE,read
sys.path.insert(0,str(SUITE))
from transcript_check import process_reference

VIEWS=('V1','V2','V3','V4','AMBIT')


def collect(base=BASE, slots=SLOTS, workflow="lammps"):
    records=[]
    for slot in slots:
        folder=base/f'h-v4-{workflow}-{100+slot}'
        calls=journal(folder)
        reference=process_reference(folder)
        fields=lines(folder/'review-components.jsonl.gz')
        for c,executions in reference.items():
            late=[op['id'] for op in executions if op['at']>calls[c]['returned_ns']]
            if not late:continue
            for view in VIEWS:
                r,=[r for r in fields if r['view']==view and r['component']=='login executions' and r['unit']==[c]]
                records.append(dict(slot=slot,mechanism='post-return execution',unit=c,view=view,verdict=r['outcome'],
                    observed=r['observed'],expected=r['expected'],reference='reference reconstruction',post_return_events=late))
        answers=lines(folder/'answers.jsonl.gz')
        metrics=read(folder/'metrics.json')['views']
        for path in sorted((folder/'scheduler').glob('*.psv')):
            j=path.stem
            commands={r.split('|',10)[10] for r in path.read_text().splitlines() if r.split('|',1)[0]==j}
            if len(commands)!=1:raise ValueError((slot,j,commands))
            command=commands.pop()
            if not command or Path(shlex.split(command)[0]).name!='srun':continue
            for view in VIEWS:
                components=[r for r in metrics[view]['routes'] if r['route']=='direct srun from login' and r['jobs'][0]==j]
                truth={k['witnessed_call'] for r in components for k in r['components'] if k['job']==j and k.get('witnessed_call')}
                if len(truth)!=1:raise ValueError(('direct login origin unconfirmed',slot,j,view))
                actual={r['unit'][0] for r in answers if r['view']==view and r['question']=='Q3'
                        and any(s['job']==j for s in (r['value'] or {}).get('submissions',[]))}
                expected=truth.pop()
                verdict='unknown' if len(actual)!=1 else 'correct' if expected in actual else 'wrong'
                records.append(dict(slot=slot,mechanism='direct srun allocation',unit=j,view=view,verdict=verdict,
                    observed=sorted(actual),expected=expected,reference='scheduler- and transcript-corroborated reconstruction'
                    if j in read(folder/'ownership-sources.json').get('acknowledged_pending_srun',{}) else 'allocation call witness',
                    submitline=command))
    return records


def main():
    rows=collect()
    dest=HERE/'mechanisms'
    dest.mkdir(exist_ok=True)
    (dest/'units.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    with (dest/'counts.csv').open('w') as stream:
        writer=csv.writer(stream)
        writer.writerow(['mechanism','view','denominator','correct','wrong','unknown'])
        for mech in sorted({r['mechanism'] for r in rows}):
            for view in VIEWS:
                selected=[r for r in rows if r['mechanism']==mech and r['view']==view]
                counts=Counter(r['verdict'] for r in selected)
                if set(counts)-{'correct','wrong','unknown'}:raise ValueError(counts)
                writer.writerow([mech,view,len(selected),*(counts[k] for k in ('correct','wrong','unknown'))])

if __name__=='__main__':main()
