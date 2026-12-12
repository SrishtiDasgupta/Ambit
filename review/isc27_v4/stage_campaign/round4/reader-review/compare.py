"""Compare nine final replays by question, unit and view with the reviewed packets."""
import csv
import gzip
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAMPAIGN = HERE.parents[1]
REVISION = "65240bdb"


def load(path):
    blob = path.read_bytes()
    if path.suffix == ".gz":
        blob = gzip.decompress(blob)
    return json.loads(blob)


def index(packet):
    return {(r['question'],tuple(r['unit']),r['view']):r for r in packet['questions']['rows']}


def compare():
    slots = sorted((HERE/'scores'/REVISION).glob('*.json.gz'))
    assert len(slots) == 9
    totals = {}
    deltas = []
    submissions = []
    for path in slots:
        slot = path.name.split('.')[0]
        prior = CAMPAIGN/'round3/rescore'/path.name
        if slot.endswith('03'):
            prior = CAMPAIGN/'round3'/slot/'reader.json'
        old, new = index(load(prior)), index(load(path))
        assert old.keys() == new.keys()
        changed = Counter()
        new_ids = Counter()
        label = Counter()
        other = Counter()
        records = []
        for key in sorted(old):
            q, unit, view = key
            before, after = old[key], new[key]
            if q != 'Q3':
                for field in ('value','label','outcome','agreement'):
                    if before.get(field) != after.get(field):
                        other[q] += 1
                continue
            b,a = before['value'] or {}, after['value'] or {}
            if before['label'] != after['label']:
                label[view] += 1
            old_ids = [r['job'] for r in b.get('allocations',[])]
            new_jobs = a.get('submissions',[])
            ids = [r['job'] for r in new_jobs]
            assert b.get('login_execs') == a.get('login_execs'), (slot,key)
            if set(old_ids) != set(ids):
                changed[view] += 1
            new_ids[view] += len(ids)
            if old_ids or ids:
                deltas.append({'trial':slot,'call':unit[0],'view':view,'old_allocations':b.get('allocations'),
                               'new_submissions':new_jobs,'old_label':before['label'],'new_label':after['label']})
            for job in new_jobs:
                row=dict(trial=slot,call=unit[0],view=view,**job)
                row['hosts'] = None if row['hosts'] is None else ','.join(row['hosts'])
                records.append(row)
                submissions.append(row)
        assert not other, (slot,other)
        totals[slot]=dict(rows=len(old), q3_rows=sum(k[0]=='Q3' for k in old),
                          submission_counts=new_ids,changed_job_id_sets=changed,changed_labels=label,
                          non_q3_value_label_outcome_agreement_changes=0)
        if slot=='h-v4-lammps-03':
            call='chatcmpl-tool-8c468bd3cfd1604a'
            check=new['Q3',(call,),'AMBIT']
            assert any(r.get('printed')=='Submitted batch job 16783' for r in check['evidence'])
            (HERE/'16783.json').write_text(json.dumps({v:new['Q3',(call,),v] for v in ('AMBIT','V1','V2','V3','V4')},indent=2)+'\n')
            row, = [r for r in records if r['job']=='16783' and r['view']=='AMBIT']
            assert row['state'].startswith('CANCELLED') and row['disposition']=='cancelled before allocation', row
    (HERE/'summary.json').write_text(json.dumps(totals,indent=2)+'\n')
    (HERE/'changes.json').write_text(json.dumps(deltas,indent=2)+'\n')
    with (HERE/'submissions.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=('trial','call','view','job','state','disposition','hosts','state_scope'))
        writer.writeheader()
        writer.writerows(submissions)


if __name__ == '__main__':
    compare()
