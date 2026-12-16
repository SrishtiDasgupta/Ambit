"""Start the next phase on the preceding package's successful push."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import time
from campaign import HERE, LOCK, REPO, publish, run
from report import report

def await_workers():
    # git atomically renames tracking refs; register their parent before checking.
    tracking='refs/remotes/private/isc27-v4-scenarios'
    directory=subprocess.check_output(['git','rev-parse','--git-path','refs/remotes/private'],cwd=REPO,text=True).strip()
    fd=os.open(REPO/directory,os.O_RDONLY)
    try:
        with closing(select.kqueue()) as queue:
            queue.control([select.kevent(fd,filter=select.KQ_FILTER_VNODE,flags=select.KQ_EV_ADD|select.KQ_EV_CLEAR,fflags=select.KQ_NOTE_WRITE)],0)
            def exists(path):
                return subprocess.run(['git','cat-file','-e',tracking+':review/isc27_v4/rq4_final/results/'+path],cwd=REPO,stderr=subprocess.DEVNULL).returncode==0
            while not exists('steps/pair-10/off.json') or not exists('steps/pair-10/on.json'):
                if any(HERE.glob('results/*/pair-*/stop.txt')):
                    raise RuntimeError('worker pair stop recorded')
                queue.control(None,1)
    finally:
        os.close(fd)

def arm(package, script, *params):
    stamp=str(time.time_ns())
    tag='f23e2e'+stamp
    label='suite-rq4-'+stamp+'-g'
    output=REPO/'temp'/('rq4-final-'+stamp)
    output.mkdir()
    with (output/'lock.log').open('x') as log:
        run('bash',LOCK,label,'bash',HERE/script,label,tag,*map(str,params),output,stdout=log,stderr=subprocess.STDOUT)
    (package/(stamp+'-source.json')).write_text(json.dumps(dict(label=label,tag=tag,directory=str(output.relative_to(REPO)))))
    return output,REPO/'temp'/('isc-campaign-shell-'+tag)

def execute():
    await_workers()
    run('shasum','-a','256','-c',HERE/'followup.sha256')
    plan=json.loads((HERE/'assignment.json').read_bytes())
    for i,order in enumerate(plan['pairs']['hermes'],1):
        p=HERE/'results/hermes'/f'pair-{i:02}'
        p.mkdir(parents=True)
        try:
            for mode in order:
                out,raw=arm(p,'burst-arm.sh',mode)
                result=json.loads((out/'sample.json').read_bytes())
                if len(result['calls'])!=1000 or any(c['exit_code'] for c in result['calls']):
                    raise ValueError('incomplete Hermes burst')
                if mode=='on':
                    q=json.loads((raw/'white-lion-login-qualification.json').read_bytes())
                    if q['controller_rc']!=0 or not q['terminal']['capture_lifecycle_complete']:
                        raise ValueError('login capture failed')
                    result['terminal']=q['terminal']
                (p/(mode+'.json')).write_text(json.dumps(result,indent=2))
        except Exception as exc:
            (p/'stop.txt').write_text(str(exc))
            publish(p,'Report stopped RQ4 Hermes pair')
            raise
        publish(p,'Publish RQ4 Hermes pair '+str(i))
    directory=HERE/'results/overhead'
    directory.mkdir()
    for name in plan['pairs']:
        pairs=[]
        for i in range(1,11):
            p=HERE/'results'/name/f'pair-{i:02}'
            pairs.append(tuple(json.loads((p/(m+'.json')).read_bytes()) for m in ['on','off']))
        (directory/(name+'.json')).write_text(json.dumps(report(name,pairs),indent=2))
    publish(directory,'Publish RQ4 paired timing intervals')
    completed={w:0 for w in [1,2,3,4,8]}
    fallback=False
    for i,width in enumerate(plan['gate_waves']+[3]*5,1):
        if width==3 and not fallback or width==8 and fallback:
            continue
        if fallback and width==4:
            width=3
        if completed[width]>=5:
            continue
        p=HERE/'results/gates'/f'wave-{i:02}-{width}'
        p.mkdir(parents=True)
        try:
            out,raw=arm(p,'gate-arm.sh',width)
            for record in out.glob('association-*.txt'):
                (p/record.name).write_bytes(record.read_bytes())
            if (out/'association-unavailable').exists():
                if width<=3 or not (p/'association-restore.txt').is_file():
                    raise ValueError('association restoration unverified')
                fallback=True
                (p/'fallback.txt').write_text('Association change refused; widths 1, 2 and 3.\n')
            else:
                gates=json.loads((out/'gates.json').read_bytes())['samples']
                acks=[json.loads(path.read_bytes()) for path in out.glob('ack-*.json')]
                if len(acks)!=width or {x['job'] for x in acks}!={x['job'] for x in gates}:
                    raise ValueError('wave membership mismatch')
                if {x['host'] for x in acks}!={'white-lion-node1'} or len({x['boot'] for x in acks})!=1 or max(x['opened_ns'] for x in acks)>min(x['release_ns'] for x in acks):
                    raise ValueError('wave overlap unverified')
                for g in gates:
                    ready=g.get('collectors_ready_ns')
                    g['capture_ready_latency_s']=(ready-g['started_ns'])/1e9 if ready is not None else None
                (p/'results.json').write_text(json.dumps(dict(width=width,gates=gates,acknowledgements=acks),indent=2))
                completed[width]+=1
        except Exception as exc:
            (p/'stop.txt').write_text(str(exc))
            publish(p,'Report RQ4 gate wave stop')
            raise
        publish(p,'Publish RQ4 gate wave '+str(i))
    if any(completed[w]!=5 for w in ([1,2,3] if fallback else [1,2,4,8])):
        raise ValueError('incomplete gate repetitions')
    summary=HERE/'results/gate-scaling'
    summary.mkdir()
    (summary/'wave-counts.json').write_text(json.dumps(completed,indent=2))
    publish(summary,'Publish final RQ4 gate scaling counts')

if __name__=='__main__':
    execute()
