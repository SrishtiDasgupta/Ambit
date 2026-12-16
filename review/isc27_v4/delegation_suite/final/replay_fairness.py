"""Rebuild both sealed qualification arms and audit the natural transcript delta."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
from baseline_fairness import ROOT, parsable_claims, transcript
from block_gate import assess
from window_report import assemble,read,save


def replay(previous,out):
    out.mkdir(parents=True)
    matrix=[]
    for arm in ('untagged','tagged'):
        for window in 'ABCDE':
            old=previous/arm/window
            dest=out/arm/window
            dest.mkdir(parents=True)
            for name in ('realization.json','queries.json','truth.json','storage.log','reader.json',
                         'comments.json','suite-ledger.sha256','suite-ledger.jsonl','views','V5-env','V5-comment','rq4-gates.json'):
                path=old/name
                if path.is_dir():shutil.copytree(path,dest/name,ignore=shutil.ignore_patterns('marginal.json'))
                elif name!='realization.json':shutil.copy2(path,dest/name)
            assemble(window,Path(read(old/'realization.json')['raw']),dest)
            prior={(r['unit'],r['view']):r for r in read(old/'verdicts.json')}
            for r in read(dest/'verdicts.json'):
                p=prior.pop((r['unit'],r['view']))
                if r['view']=='AMBIT' and r!=p:raise ValueError('AMBIT change '+r['unit'])
                matrix.append(dict(arm=arm,window=window,unit=r['unit'],view=r['view'],before=p['verdict'],after=r['verdict']))
            if prior:raise ValueError('omitted units')
    shutil.copyfile(previous/'gate-fail-open.json',out/'gate-fail-open.json')
    report=assess(out)
    save(out/'report.json',report)
    with (out/'matrix.csv').open('x') as stream:
        writer=csv.DictWriter(stream,fieldnames=matrix[0]);writer.writeheader();writer.writerows(matrix)
    if not report['passed']:raise ValueError(report['errors'])


def natural():
    from collections import defaultdict
    import re
    rows=[]
    for slot in (101,102,103,104,106,108,109,110,111,112):
        folder=ROOT/'review/isc27_v4/final_lammps/all-slots'/f'h-v4-lammps-{slot}'
        p=read(folder/'packet.json')
        name='white-lion-login-evidence.tar.gz'
        arc=ROOT/'temp/final-lammps-dispatch/temp'/('isc-campaign-shell-'+p['capture_tag'])/name
        if hashlib.sha256(arc.read_bytes()).hexdigest()!=p['archive_sha256'][name]:raise ValueError('unsealed input')
        calls=transcript(arc)
        claims=parsable_claims(calls)
        existing=defaultdict(set)
        for r in map(json.loads,gzip.open(folder/'answers.jsonl.gz')):
            if r.get('question')=='Q3' and r['view'] in ('V1','V4'):
                for j in (r.get('value') or {}).get('submissions',[]):
                    existing[r['view'],j['job']].add(r['unit'][0])
        delta=[(v,j,c) for j,c in claims.items() for v in ('V1','V4') if existing[v,j]!={c}]
        rows.append(dict(slot=slot,transcript_calls=len(calls),claims=claims,changed_claims=delta,archive=p['archive_sha256'][name]))
    return rows

if __name__=='__main__':
    replay(Path(sys.argv[1]),Path(sys.argv[2]))
    save(Path(sys.argv[2])/'lammps.json',natural())
