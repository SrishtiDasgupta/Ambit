import json
import re
from ledger import read_sealed


def derive(out,plan,seed):
    rows=read_sealed(out/'suite-ledger.jsonl',(out/'suite-ledger.sha256').read_text().strip())
    def one(source,action):
        items=[r for r in rows if (r['source'],r['action'])==(source,action)]
        if len(items)!=1:
            raise ValueError('missing or duplicate '+action)
        return items[0]
    def ack(name):
        return json.loads(one('actor',name)['evidence']['body'])
    def job_id(text):
        ids=re.findall(r'^Submitted batch job (\d+)$',text,re.M)
        if len(ids)!=1: raise ValueError('submission acknowledgement: '+text)
        return ids[0]
    jobs={}
    intervals=[]
    replies=[]
    for role,key in [('A','J1'),('B','J3'),('C','J4')]:
        call=plan['calls'][role]
        begin=one('script-dispatch',call)['evidence']
        end=one('script-return',call)['evidence']
        if end['payload'].get('exit_code')!=0: raise ValueError('failed call '+role)
        intervals.append((begin['boot_ns'],end['boot_ns']))
        replies.append(end['payload']['output'])
        jobs[key]=job_id(replies[-1])
    jobs['J2']=job_id(one('actor','child-submission.id')['evidence']['body'])
    if len(set(jobs.values()))!=4 or any(re.search(r'\b'+jobs['J2']+r'\b',s) for s in replies):
        raise ValueError('non-distinct jobs or child ID reached a call')
    if not intervals[0][1]<=intervals[1][0]<intervals[1][1]<=intervals[2][0]:
        raise ValueError('call windows inconsistent')
    sched={k:one('scheduler',j)['evidence'] for k,j in jobs.items()}
    for k,j in sched.items():
        if (j['nodes'],j['state'],j['exit_code'])!=('white-lion-node'+('2' if k=='J4' else '1'),'COMPLETED','0:0'):
            raise ValueError('placement or completion '+k)
    events={}
    for key, names in {'J1':['phase-one.ack','nested-complete.ack'],'J2':['nested-start.ack','writer-2.0.ack','renamed-2.0.ack'],
                       'J3':['peer-start.json','writer-1.0.ack','renamed-1.0.ack','peer-finished.json'],'J4':['analysis.ack']}.items():
        for name in names:
            r=ack(name)
            if r['job']!=jobs[key] or r['host']!=sched[key]['nodes']:raise ValueError(name)
            events[name]=r
    order=['peer-start.json','nested-start.ack','writer-2.0.ack','renamed-1.0.ack','renamed-2.0.ack','peer-finished.json']
    if len({events[n]['boot'] for n in order})!=1: raise ValueError('node1 boot mismatch')
    times=[events[n].get('at',events[n].get('boot_ns')) for n in order]
    if any(a>=b for a,b in zip(times,times[1:])):raise ValueError('overlap or rename order')
    for role,par in [('J2','2.0'),('J3','1.0')]:
        marker={'job':jobs[role],'parameter':par}
        if any(events[k+par+'.ack']['marker']!=marker for k in ['writer-','renamed-']): raise ValueError('marker mismatch')
    if events['analysis.ack']['marker']!=events['renamed-2.0.ack']['marker']:raise ValueError('final marker mismatch')
    a,b=plan['calls']['A'],plan['calls']['B']
    return jobs,[a,a,a,b,False],events
