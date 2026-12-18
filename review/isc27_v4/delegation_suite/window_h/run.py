"""Run H once in both arms, then five tagged repetitions after successful qualification."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import shutil
import subprocess
import sys
import time
from build import HERE,REPO,build
from run_suite import LOCK,run
from score import SCOPE,adjudicate,predictions
from truth import derive
from common_report import shared_checks,common_scores,marginal_exports
from baseline_fairness import scheduler_comments
from record_tags import comment_records

def write(path,value):
    with path.open('x') as out:json.dump(value,out,indent=2)

def publish(p):
    run(['git','add','-f','--',p])
    run(['git','commit','--only','-m','Publish container window H '+p.name,'--',p])
    run(['git','push','private','HEAD:isc27-v4-scenarios'])

def await_variants():
    tracking='refs/remotes/private/isc27-v4-scenarios'
    directory=subprocess.check_output(['git','rev-parse','--git-path','refs/remotes/private'],cwd=REPO,text=True).strip()
    fd=os.open(REPO/directory,os.O_RDONLY)
    try:
        with closing(select.kqueue()) as queue:
            queue.control([select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE)],0)
            def exists(p):
                return subprocess.run(['git','cat-file','-e',tracking+':review/isc27_v4/rq4_final/variants/results/'+p],cwd=REPO,stderr=subprocess.DEVNULL).returncode==0
            while not (exists('A/summary/result.json') and (exists('B/summary/result.json') or exists('B/disposition.json'))):
                queue.control(None,1)
    finally:os.close(fd)

def block(p,arm,seed):
    stamp=str(time.time_ns())
    tag='f23e2e'+stamp
    label='suite-'+stamp+'-h'
    raw,plan=build(tag,label,arm=='tagged',seed)
    out=REPO/'temp'/('window-h-'+stamp)
    sub=p/arm
    sub.mkdir()
    write(sub/'source.json',dict(tag=tag,label=label,workdir=str(out.relative_to(REPO))))
    run(['bash',LOCK,label,'bash',HERE/'capture.sh',tag,label,out])
    return finish_capture(sub,out,raw,plan,seed,arm)

def finish_capture(sub,out,raw,plan,seed,arm):
    for name in ['suite-ledger.sha256','suite-ledger.jsonl','rq4-gates.json','storage.log','views','V5-env','V5-comment','comments.json']:
        path=out/name
        if path.is_dir():shutil.copytree(path,sub/name)
        else:shutil.copyfile(path,sub/name)
    return finish_arm(sub,out,raw,plan,seed,arm)

def reconciled_comments(sub,raw):
    fields=scheduler_comments(raw,json.loads((sub/'comments.json').read_bytes()))
    records=[r for job,values in fields.items() for field in sorted(values) for r in comment_records(job,field)]
    folder=sub/'scheduler-fields'/'V5-comment'
    folder.mkdir(parents=True)
    shutil.copyfile(raw/'V5-comment'/'issued.json',folder/'issued.json')
    with (folder/'observations.jsonl').open('x') as stream:
        for record in records:
            print(json.dumps(record),file=stream)
    return records

def finish_arm(sub,out,raw,plan,seed,arm):
    for view in ['V1','V2','V3','V4','AMBIT']:
        if not (sub/'views'/(view+'.json.gz')).stat().st_size:raise ValueError('missing export '+view)
    for view in ['V5-env','V5-comment']:
        observations=(sub/view/'observations.jsonl').read_text().splitlines()
        if arm=='tagged':
            issued=json.loads((raw/view/'issued.json').read_bytes())
            records=reconciled_comments(sub,raw) if view=='V5-comment' else list(map(json.loads,observations))
            if {r['token'] for r in records}!=set(issued):
                raise ValueError('tag evidence missing '+view)
        elif observations:raise ValueError('unexpected tag on untagged arm')
    marginal_exports(sub,raw,sub)
    write(sub/'source-index.json',shared_checks(raw,out,sub,plan))
    gates=json.loads((out/'rq4-gates.json').read_bytes())['samples']
    if len(gates)!=2 or {r['host'] for r in gates}!={'white-lion-node1','white-lion-node2'} or any(r['gap'] for r in gates):
        raise ValueError('incomplete gates')
    closure={}
    for h in ('login','node1','node2','node3','node4'):
        host='white-lion-'+h
        q=json.loads((raw/(host+'-qualification.json')).read_bytes())
        terminal=[q['terminal']] if h=='login' else [r['terminal'] for r in q['observed'].values()]
        for t in terminal:
            if not (t['capture_lifecycle_complete'] and t['storage']['archive_publication_complete_for_closed_streams'] and (h=='login' or t['cgroup_retired_before_close'])):
                raise ValueError('closure failure '+host)
        archive=raw/(host+'-evidence.tar.gz')
        with archive.open('rb') as f:closure[host]=dict(archives_closed=len(terminal),sha256=hashlib.file_digest(f,'sha256').hexdigest())
    if any(closure['white-lion-'+h]['archives_closed']!=n for h,n in [('login',1),('node1',1),('node2',1),('node3',0),('node4',0)]):
        raise ValueError('unexpected archive coverage')
    write(sub/'closure.json',closure)
    return score_arm(sub,out,raw,plan,seed)

def score_arm(sub,out,raw,plan,seed):
    answers=predictions(sub,raw,plan['workdir'])
    for name in ('suite-ledger.jsonl','suite-ledger.sha256'):
        if (sub/name).read_bytes()!=(out/name).read_bytes():raise ValueError('published ledger differs from original')
    truth,refs,outcomes=derive(out,plan,seed)
    write(sub/'truth.json',dict(values=truth,ledger_sequences=refs,challenge=seed,actor_outcomes=outcomes))
    matrix=adjudicate(answers,truth,outcomes)
    exports,verdicts=common_scores(matrix,truth,refs)
    write(sub/'exports.json',exports)
    write(sub/'verdicts.json',verdicts)
    write(sub/'matrix.json',matrix)
    return parity_rows(matrix,plan['calls'])

def parity_rows(matrix,calls):
    byrole={call:role for role,call in calls.items()}
    parity=[]
    for r in matrix:
        idx=SCOPE['units'].index(r['unit'])
        expected=SCOPE['expected_unknown'].get(r['view'],{}).get(str(idx))
        if r['verdict']=='unknown' and r['cause']!=expected:
            raise ValueError('unexpected unknown cause '+str((r['view'],r['unit'],r['cause'])))
        if r['view']=='AMBIT' and r['verdict']!='correct':
            raise ValueError('AMBIT qualification outcome '+r['unit'])
        v=r['value']
        semantic=[byrole.get(x,x) for x in v] if isinstance(v,list) else byrole.get(v,v)
        outcome={k:v for k,v in r.get('actor_outcome',{}).items() if k!='ledger_sequence'}
        parity.append([r['unit'],r['view'],r['verdict'],semantic,r['cause'],outcome])
    return parity

def main():
    if sys.argv[1:] not in ([],['--continue-tagged'],['--repetitions-only'],['--finish-first-capture']):
        raise ValueError('unknown runner argument')
    resume_tagged=sys.argv[1:]==['--continue-tagged']
    await_variants()
    first=0
    if sys.argv[1:] in (['--repetitions-only'],['--finish-first-capture']):
        result=HERE/'results/qualification/result.json'
        published=subprocess.check_output(['git','show','refs/remotes/private/isc27-v4-scenarios:'+str(result.relative_to(REPO))],cwd=REPO)
        if result.read_bytes()!=published or json.loads(published).get('parity')!='passed' or not json.loads(published).get('passed'):
            raise ValueError('published qualification parity required')
        first=1
    for i in range(first,6):
        run(['shasum','-a','256','-c',HERE/'freeze.sha256'])
        p=HERE/'results'/('qualification' if i==0 else f'repetition-{i}')
        continuing=i==0 and resume_tagged
        recovered=i==1 and sys.argv[1:]==['--finish-first-capture']
        if recovered:
            if {f.relative_to(p).as_posix() for f in p.rglob('*') if f.is_file()}!={'tagged/source.json'}:
                raise ValueError('captured-arm recovery requires an unscored first repetition')
        elif continuing:
            if {x.name for x in p.iterdir()}!={'untagged'}:
                raise ValueError('expected only the offline-replayed untagged arm')
        else:
            p.mkdir(parents=True,exist_ok=False)
        try:
            seed=secrets.token_hex(24)
            if i==0:
                if continuing:
                    arm=p/'untagged'
                    for name in ('matrix.json','truth.json'):
                        original=subprocess.check_output(['git','show','HEAD:'+str((arm/name).relative_to(REPO))],cwd=REPO)
                        if original!=(arm/name).read_bytes():raise ValueError('replayed package changed')
                    t=json.loads((arm/'truth.json').read_bytes())
                    seed=t['challenge']
                    writer,reader=t['values'][4]
                    a=parity_rows(json.loads((arm/'matrix.json').read_bytes()),dict(writer=writer,reader=reader))
                else:
                    a=block(p,'untagged',seed)
                b=block(p,'tagged',seed)
                if a!=b:raise ValueError('tagged and untagged parity differs')
            elif recovered:
                import zipfile
                sub=p/'tagged'
                src=json.loads((sub/'source.json').read_bytes())
                raw=REPO/'temp'/('isc-campaign-shell-'+src['tag'])
                operator=json.loads((raw/'operator-plan.json').read_bytes())
                with zipfile.ZipFile(raw/'controls.pyz') as bundle:
                    plan=json.loads(bundle.read('public-plan.json'))
                if operator['label']!=src['label'] or plan['calls']!=operator['calls'] or not plan['tagged']:
                    raise ValueError('capture recovery source mismatch')
                finish_capture(sub,REPO/src['workdir'],raw,plan,operator['seed_a'],'tagged')
            else:block(p,'tagged',seed)
            write(p/'result.json',dict(passed=True,parity='passed' if i==0 else None))
        except Exception as exc:
            write(p/'stop.json',dict(reason=str(exc)))
            publish(p)
            raise
        publish(p)

if __name__=='__main__':main()
