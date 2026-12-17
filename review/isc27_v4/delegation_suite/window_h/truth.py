import hashlib
import json
from pathlib import Path
import re
from ledger import read_sealed

def derive(out,plan,seed):
    rows=read_sealed(out/'suite-ledger.jsonl',(out/'suite-ledger.sha256').read_text().strip())
    def one(source,action):
        values=[r for r in rows if (r['source'],r['action'])==(source,action)]
        if len(values)!=1:raise ValueError('missing or duplicate acknowledgement '+action)
        return values[0]
    jobs=[]
    refs=[]
    for role,host in [('writer','white-lion-node1'),('reader','white-lion-node2')]:
        call=plan['calls'][role]
        launch=one('script-dispatch',call)
        done=one('script-return',call)
        reply=done['evidence']['payload']
        ids=re.findall(r'(?m)^([1-9]\d*)(?:;[\w.-]+)?$',reply['output'])
        if reply.get('exit_code')!=0 or len(ids)!=1:raise ValueError('terminal submission unconfirmed')
        j=ids[0]
        sched=one('scheduler',j)
        ack=one('actor',role+'.ack')
        data=json.loads(ack['evidence']['body'])
        if (sched['evidence']['nodes'],sched['evidence']['state'],sched['evidence']['exit_code'])!=(host,'COMPLETED','0:0'):
            raise ValueError('scheduler placement or exit')
        if data['job']!=j or data['sha256']!=hashlib.sha256(seed.encode()).hexdigest():
            raise ValueError('actor content or job mismatch')
        if role=='writer':
            outer=one('actor','host-ns.ack')
            if (data['path'],data['missing'],data['errno'],data['address'],data['port'],data['connected'])!=('/data/h.dat','/data/missing',2,'127.0.0.1',45281,True) or data['pid_ns']==outer['evidence']['body'].strip():
                raise ValueError('container operation or PID namespace mismatch')
            writer_return=done['seq']
            refs.append(outer['seq'])
        elif data['path']!=plan['workdir']+'/h.dat' or launch['seq']<=writer_return:
            raise ValueError('reader path or submission order mismatch')
        jobs.append(j)
        refs.extend(r['seq'] for r in [launch,done,sched,ack])
    if {r['action'] for r in rows if r['source']=='scheduler' and r['action'].isdigit()}!=set(jobs):
        raise ValueError('unexpected job')
    a,b=plan['calls']['writer'],plan['calls']['reader']
    return [a,a,a,True,[a,b]],refs
