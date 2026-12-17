"""One qualification then five composite blocks. Publish stops and never retry a scored arm."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import time
import zipfile
import sys
from call_validator import validate

from build import HERE, REPO, build
from run_suite import LOCK, run
from score_case import predictions
from baseline_fairness import transcript
from truth import derive
from window_report import storage_samples

SCOPE=json.loads((HERE/'scope.json').read_bytes())

def save(path,data):
    with path.open('x') as out:json.dump(data,out,indent=2)

def publish(folder):
    run(['git','add','-f','--',folder])
    run(['git','commit','--only','-m','Publish nested shared-path case '+folder.name,'--',folder])
    run(['git','push','private','HEAD:isc27-v4-scenarios'])

def graph(d,ids,root,call):
    jobs={j['job']:j['job_key'] for j in d['jobs']}
    nodes={}
    edges=[]
    def vertex(kind,identity):
        key=kind+' '+json.dumps(identity,sort_keys=True)
        nodes[key]=dict(kind=kind,identity=identity)
        return key
    def edge(a,b,k,ref):
        edges.append(dict(source=a,target=b,kind=k,evidence=ref))
    def proc(o):
        return vertex('process',[o['host'],o['boot'],o['pid'],o.get('birth')])
    ops=d['operations']
    parent_job=None
    for name in ('J1','J2'):
        j=ids[name]
        matches=[b for b in d['bindings'] if str(b['job'])==j and b['status']=='unique' and b.get('binding',{}).get('native_pid')]
        if len(matches)!=1:continue
        b=matches[0]
        native=b['binding']
        records=[o for o in ops if o.get('pid')==native['native_pid'] and o['host']==native['native_host'] and o['boot']==native['native_boot_id'] and o.get('operation')=='exec' and o.get('at')==native['exec_boot_ns']]
        if len(records)!=1:continue
        o=records[0]
        jv=vertex('job',jobs[j])
        if name=='J1' and o.get('call')==call:
            edge(vertex('tool call',call),proc(o),'credited launcher lineage',o['evidence'])
        if name=='J2' and parent_job and b.get('submitter_job')==ids['J1'] and b.get('batch_origin',{}).get('verified'):
            step=vertex('step',[jobs[ids['J1']],'batch'])
            edge(parent_job,step,'job step',b['scheduler'])
            edge(step,proc(o),'verified batch ancestry',b['batch_origin'])
        edge(proc(o),jv,'E1',b)
        parent_job=jv
    files=[]
    for role,mode,path in [('J2','write',f'.msd.{ids["J2"]}.tmp'),('J4','read','msd.dat')]:
        found=[o for o in ops if o.get('job')==ids[role] and o['operation']=='open' and o.get('success') and o.get(mode) and o.get('host_path')==str(root/'results'/path)]
        for o in found:
            files.append(o)
            jv=vertex('job',jobs[ids[role]])
            if o.get('tree'):
                step=vertex('step',[jobs[ids[role]],o['tree']['step']])
                edge(jv,step,'job step',o['tree']['evidence'])
                edge(step,proc(o),'verified process ancestry',o['tree']['evidence'])
            edge(proc(o),vertex('open',o['id']),mode+'-open',o['evidence'])
    return dict(vertices=nodes,edges=edges,file_opens=files)

def arm(p,mode,seed):
    stamp=str(time.time_ns());tag='f23e2e'+stamp;label='suite-'+stamp+'-composite'
    raw,plan=build(tag,label,mode=='tagged',seed)
    out=REPO/'temp'/('composite-'+stamp)
    sub=p/mode;sub.mkdir()
    save(sub/'source.json',dict(tag=tag,label=label,directory=str(out.relative_to(REPO))))
    run(['bash',LOCK,label,'bash',HERE/'capture.sh',tag,label,out])
    return evaluate(p,mode,seed,raw,plan,out)

def evaluate(p,mode,seed,raw,plan,out):
    sub=p/mode
    for name in ('suite-ledger.sha256','suite-ledger.jsonl','rq4-gates.json','storage.log','relocate.log','views','V5-env','V5-comment','comments.json'):
        src=out/name
        if src.is_dir():shutil.copytree(src,sub/name)
        else:shutil.copyfile(src,sub/name)
    storage_samples((out/'storage.log').read_text())
    ids,truth,events=derive(out,plan,seed)
    save(sub/'truth.json',dict(jobs=ids,answers=truth,events=events))
    closure={}
    for h in ('login','node1','node2','node3','node4'):
        host='white-lion-'+h
        q=json.loads((raw/(host+'-qualification.json')).read_bytes())
        terminal=[q['terminal']] if h=='login' else [v['terminal'] for v in q['observed'].values()]
        if h!='login' and set(q['observed'])!={ids[k] for k,n in [('J1','node1'),('J2','node1'),('J3','node1'),('J4','node2')] if n==h}:
            raise ValueError('capture inventory mismatch '+host)
        if any(not (t['capture_lifecycle_complete'] and t['storage']['archive_publication_complete_for_closed_streams'] and (h=='login' or t['cgroup_retired_before_close'])) for t in terminal):
            raise ValueError('incomplete closure '+host)
        with (raw/(host+'-evidence.tar.gz')).open('rb') as f:closure[host]=hashlib.file_digest(f,'sha256').hexdigest()
    save(sub/'closure.json',closure)
    gates=json.loads((out/'rq4-gates.json').read_bytes())['samples']
    if len(gates)!=4 or {g['job'] for g in gates}!=set(ids.values()) or any(g['gap'] for g in gates):raise ValueError('gate gap or missing job')
    answers,data,snap=predictions(out,raw,plan,ids)
    save(sub/'transcript.json',transcript(raw/'white-lion-login-evidence.tar.gz'))
    journal=[json.loads(l) for l in (raw/'operator-events.jsonl').read_text().splitlines()]
    save(sub/'operator-journal.json',journal)
    login=json.loads((raw/'white-lion-login-qualification.json').read_bytes())
    validate(journal,plan['calls'].values(),login['terminal']['boot_id'],raw.name)
    save(sub/'accounting.json',[dict(j,submit_locator=snap.get(j['job'])) for j in data['jobs']])
    tree=graph(data,ids,Path(plan['workdir']),plan['calls']['A'])
    if 'value' in answers['AMBIT'][2]:
        reads=[o for o in tree['file_opens'] if o.get('read') and o.get('job')==ids['J4']]
        for r in reads:
            for w in tree['file_opens']:
                if w.get('write') and w.get('nfs_identity') and w['nfs_identity']==r.get('nfs_identity'):
                    tree['edges'].append(dict(source='open '+json.dumps(w['id']),target='open '+json.dumps(r['id']),kind='producer dependency',evidence=answers['AMBIT'][2]['refs']))
    save(sub/'tree.json',tree)
    matrix=[];errors=[];parity=[]
    reverse={v:k for k,v in plan['calls'].items()}
    for v,cols in answers.items():
        for i,col in enumerate(cols):
            value=col.get('value');cause=col.get('unknown_cause')
            applicable=SCOPE['applicability'][v][i]=='1'
            verdict=('not applicable' if not applicable else 'unknown' if value is None else 'correct' if value==truth[i] else 'wrong')
            matrix.append(dict(question=SCOPE['units'][i],view=v,verdict=verdict,value=value if applicable else None,
                               cause=cause if applicable else None,evidence=col.get('refs',[])))
            if verdict=='unknown' and cause not in SCOPE['allowed_unknown'][v][i]:errors.append((v,i,cause))
            if v=='AMBIT' and verdict!='correct':errors.append((v,i,verdict))
            if v in ('AMBIT','V1','V2','V3','V4','host/time'):
                parity.append((v,i,verdict,reverse.get(value,value),cause))
    save(sub/'matrix.json',matrix)
    if errors:raise ValueError('frozen checks: '+str(errors))
    return parity

def replay_untagged(p):
    old=HERE/'results/qualification/untagged'
    source=json.loads((old/'source.json').read_bytes())
    raw=REPO/'temp'/('isc-campaign-shell-'+source['tag'])
    out=REPO/source['directory']
    closure=json.loads((old/'closure.json').read_bytes())
    for host,pin in closure.items():
        with (raw/(host+'-evidence.tar.gz')).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=pin:raise ValueError('archive mismatch '+host)
    for f in old.rglob('*'):
        if not f.is_file():continue
        rel=f.relative_to(old)
        if (out/rel).is_file() and (out/rel).read_bytes()!=f.read_bytes():raise ValueError('retained export mismatch '+str(rel))
    with zipfile.ZipFile(raw/'controls.pyz') as z:plan=json.loads(z.read('public-plan.json'))
    seed=json.loads((raw/'operator-plan.json').read_bytes())['seed_a']
    sub=p/'untagged';sub.mkdir()
    shutil.copyfile(old/'source.json',sub/'source.json')
    result=evaluate(p,'untagged',seed,raw,plan,out)
    for name in ['operator-journal.json','truth.json','closure.json','transcript.json']:
        if json.loads((sub/name).read_bytes())!=json.loads((old/name).read_bytes()):raise ValueError('retained evidence mismatch '+name)
    return seed,result

def main():
    for index in range(6):
        for name in ('projection.sha256','qualification.sha256'):
            run(['shasum','-a','256','-c',HERE/name])
        p=HERE/'results'/('qualification-validator-v2' if index==0 else f'repetition-{index}')
        offline=index==0 and sys.argv[1:]==['--replay-untagged']
        p.mkdir(parents=True,exist_ok=index==0 and not offline)
        if (p/'stop.json').exists():raise ValueError('prior qualification stop')
        try:
            seed=secrets.token_hex(24)
            if index==0:
                checkpoint=p/'untagged-parity.json'
                if offline:
                    seed,plain=replay_untagged(p)
                    save(checkpoint,dict(seed=seed,parity=plain))
                    publish(p)
                    return
                published=subprocess.check_output(['git','show','refs/remotes/private/isc27-v4-scenarios:'+str(checkpoint.relative_to(REPO))],cwd=REPO)
                if checkpoint.read_bytes()!=published:raise ValueError('unpublished offline replay')
                saved=json.loads(published)
                seed,plain=saved['seed'],[tuple(row) for row in saved['parity']]
            else:
                plain=arm(p,'untagged',seed)
            tagged=arm(p,'tagged',seed)
            if plain!=tagged:raise ValueError('non-tag view parity mismatch')
            save(p/'result.json',dict(passed=True,parity=True))
        except Exception as exc:
            save(p/'stop.json',dict(reason=str(exc)))
            publish(p)
            raise
        publish(p)
    for name in ('followup','variants'):
        run(['launchctl','bootstrap',f'gui/{os.getuid()}',REPO/'temp'/f'rq4-final-{name}.plist'])

if __name__=='__main__':main()
