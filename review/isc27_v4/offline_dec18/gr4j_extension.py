"""Reporting supplement. No changes to the evaluated reader or its verdicts."""
import csv
import hashlib
import json
import re
import tarfile
from collections import Counter, defaultdict
from pathlib import Path
from denominators import VIEWS, collect
from natural_sweep import BASE, journal, lines, natural_rows, raw_folder
from sweep import HERE, ROOT, read, save

GR = HERE.parent/'final_gr4j/results'
REPLAY = GR.parent/'final-replay'
OUT = REPLAY/'analysis'
LEDGER = read(REPLAY/'ledger.json')
LABEL = 'scheduler/transcript reconstruction'


def table(name, rows):
    with (OUT/name).open('w') as stream:
        writer=csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def account(folder):
    result={}
    for path in (folder/'scheduler').glob('*.psv'):
        for line in path.read_text().splitlines():
            row=line.split('|',10)
            if len(row)==11:
                result[row[0]]=row
    return result


def transcript(folder):
    path=raw_folder(folder)/'white-lion-login-evidence.tar.gz'
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==read(folder/'packet.json')['archive_sha256'][path.name]
    with tarfile.open(path) as a:
        return read_messages(a)


def read_messages(archive):
    return json.load(archive.extractfile('harness/journal/hermes-outcome.json'))['messages']


def owners102():
    folder=GR/'h-v4-gr4j-102'
    m=transcript(folder)
    launch=m[57]['tool_calls'][0]
    cmd=json.loads(launch['function']['arguments'])['command']
    start,end=(json.loads(m[i]['content']) for i in [58,60])
    assert m[58]['tool_call_id']==launch['id'] and m[60]['name']=='process_manage'
    assert start['pid']==end['pid'] and start['session_id']==end['session_id']
    assert end['command']==cmd and end['status']=='exited' and end['exit_code']==0
    assert cmd=='for c in alder birch cedar fir; do cat run_catch.slurm | sed "s/{catch}/$c/g" > ${c}.slurm; sbatch ${c}.slurm; done'
    ids=[re.fullmatch(r'Submitted batch job (\d+)',s)[1] for s in end['output_preview'].splitlines()]
    ac=account(folder)
    assert len(ids)==len(set(ids))==4
    for j,c in zip(ids,'alder birch cedar fir'.split()):
        assert ac[j][-1]==f'sbatch {c}.slurm'
    owners={j:launch['id'] for j in ids}
    old=read(folder/'ownership-sources.json')['direct_batch']
    owners.update({j:v[0] for j,v in old.items()})
    assert set(owners)==set(read(folder/'packet.json')['jobs_submitted'])
    return owners


def overlay(folder, rows):
    if folder.name!='h-v4-gr4j-102':return rows
    owners=owners102()
    for r in rows:
        unit=r['unit'][0]
        if r['outcome']!='no witness':continue
        if r['component']=='submitted job set':
            expected=sorted(j for j,c in owners.items() if c==unit)
        elif r['component']=='job submitting call':
            expected=owners[unit]
        else:continue
        r.update(expected=expected,verdict_basis=LABEL,outcome='unknown' if r['observed'] is None else
                 'correct' if expected==r['observed'] else 'wrong')
    return rows


def witness_report():
    changed=[]
    for number in [102,109,112]:
        folder=GR/f'h-v4-gr4j-{number}'
        rows=[r for r in lines(folder/'review-components.jsonl.gz') if r['outcome']=='no witness' and
              r['component'] in ('job submitting call','submitted job set') and r['view'] in ('AMBIT','V4')]
        for r in overlay(folder,rows):
            changed.append(dict(slot=number,component=r['component'],view=r['view'],unit=r['unit'][0],
                before='no witness',after=r['outcome'],expected=json.dumps(r['expected']),observed=json.dumps(r['observed']),
                basis=r.get('verdict_basis') if r['outcome']!='no witness' else 'unnumbered rejection; incomplete job-to-call witness'))
    table('witness-units.csv',changed)
    for n,j,line in [(109,'17638',112),(112,'17642',38)]:
        f=GR/f'h-v4-gr4j-{n}'
        out=json.loads(transcript(f)[line]['content'])
        assert 'Requested node configuration is not available' in out['output'] and j not in out['output']
        assert account(f)[j][1]=='FAILED'


def main():
    OUT.mkdir(exist_ok=True)
    witness_report()
    slots=[int(i['slot'].split('-')[-1])-100 for i in LEDGER if i['population']=='GR4J']
    rows=list(natural_rows(GR,slots,'GR4J',overlay))
    save(rows,OUT/'sweep')
    counts=Counter((r['setting'],r['verdict']) for r in rows)
    table('sweep-totals.csv',[dict(setting=s,**{v:counts[s,v] for v in ['correct','wrong','unknown','no witness']}) for s in sorted({s for s,v in counts})])
    mechanisms=collect(GR,slots,'gr4j')
    (OUT/'mechanism-units.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in mechanisms))
    table('mechanisms.csv',[dict(mechanism=m,view=v,**{k:sum(r['view']==v and r['mechanism']==m and r['verdict']==k for r in mechanisms) for k in ['correct','wrong','unknown']}) for m in ['post-return execution','direct srun allocation'] for v in VIEWS])

if __name__=='__main__':main()
