"""Name the call behind each additional wrong job-set entry."""
import json
from pathlib import Path
from sweep import HERE,read,cohorts
from natural_sweep import BASE,lines

def mapping(rows):
    out={}
    for call,jobs in rows:
        for j in jobs or []:
            if j in out and out[j]!=call:raise ValueError(('conflicting truth',j))
            out[j]=call
    return out


def main():
    by_window={(rep,w):f for rep,w,f in cohorts()}
    for dataset in ('sweep-results','natural-results'):
        reports=[]
        for r in map(json.loads,(HERE/dataset/'newly-wrong.jsonl').read_text().splitlines()):
            pred,truth=r['chosen'],r['truth']
            if isinstance(pred,list) and isinstance(truth,list):
                if r['population']=='LAMMPS':
                    call=r['unit'].split('/')[0]
                    frozen=lines(BASE/f"h-v4-lammps-{100+r['repetition']}"/'review-components.jsonl.gz')
                    creators=mapping((x['unit'][0],x['expected']) for x in frozen
                                     if x['view']=='V4' and x['component']=='submitted job set')
                else:
                    folder=by_window[r['repetition'],r['population'].split('-')[-1]]
                    call=read(folder/'queries.json')[r['unit']]['subject']
                    actors=read(folder/'truth.json')
                    coords=read(folder/'queries.json')
                    creators={coords[k]['subject']:a['value'] for k,a in actors.items() if k.endswith('creator')}
                for j in sorted(set(pred)-set(truth)):
                    reports.append(dict(r,job=j,chosen_call=call,true_call=creators.get(j),
                        truth_status='scripted no call' if j in creators and creators[j] is None else
                        'witnessed' if j in creators else 'other call not witnessed by this unit'))
                for j in sorted(set(truth)-set(pred)):
                    reports.append(dict(r,job=j,chosen_call=None,true_call=call,truth_status='omitted from submitted set'))
            else:
                reports.append(dict(r,chosen_call=pred,true_call=truth,truth_status='scripted no call' if truth is None else 'witnessed'))
        (HERE/dataset/'newly-wrong-calls.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in reports))

if __name__=='__main__':main()
