"""Experimental, process-local interventions after transport verification."""
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
RELEASE=Path('/var/lib/ambit-review-submitline-v1')
BASE=Path('/nfshome/ambit-final-releases/65c8bdfe5bbd1767d2f6a538f9a57040edcc763c')
VARIANTS=('intact','E1','srun','salloc','NFS','executors','handover','inheritance','guard','time-guess')


def load():
    pins=json.loads((HERE/'submitline-pins.json').read_bytes())
    for name,pin in pins.items():
        if hashlib.sha256((RELEASE/name).read_bytes()).hexdigest()!=pin:raise ValueError(name)
    sys.path.insert(0,str(BASE))
    import src.ambit
    src.ambit.__path__.insert(0,str(RELEASE))
    sys.path.insert(0,str(RELEASE))


@contextmanager
def intervention(name):
    from src.ambit import isc_campaign_v4_normalize as n, isc_launcher_guard as guard
    from src.ambit import isc_launcher_binding as binding, isc_launcher_replay as replay
    from src.ambit import isc_campaign_call_witness as journal, nfs_open_identity as handles
    with ExitStack() as stack:
        def replace(module,key,func):stack.enter_context(patch.object(module,key,func))
        if name=='E1':
            for module in (n,replay):
                original=module.decode_successful_exec_with_stdout
                def decoded(raw,decoder=original):
                    return [r for r in decoder(raw) if not isinstance(r,n.TrustedSbatchStdout)]
                replace(module,'decode_successful_exec_with_stdout',decoded)
        elif name in ('srun','salloc'):
            original=n.retained
            def retained(root,manifest,key,default=None):
                obj=original(root,manifest,key,default)
                if key=='operator/launcher-evidence.json' and obj:
                    return dict(obj,receipts=[r for r in obj['receipts'] if r.get('launcher')!=name])
                return obj
            replace(n,'retained',retained)
        elif name=='NFS':
            replace(handles,'open_identities',lambda *args:{})
        elif name=='executors':
            original=journal.witnessed_views
            def views(events,**kwargs):
                return original([e for e in events if e['kind']!='executor'],**kwargs)
            replace(journal,'witnessed_views',views)
        elif name=='handover':
            # clean gates only ProcessGroups' old_tid -> leader repair.
            original=n.ProcessGroups
            def groups(events,*,clean=True):
                return original(events,clean=False)
            replace(n,'ProcessGroups',groups)
            replace(replay,'ProcessGroups',groups)
        elif name=='guard':
            for module in (guard,binding):replace(module,'ownership_guard',lambda *args,**kw:'pass')
        elif name in ('inheritance','time-guess'):
            # Only replace propagation through a compute-side submitter. Preserve
            # every separately authenticated login creator and step receipt.
            inventory=n.call_inventory
            saved={}
            def collect(*args,**kw):
                result=inventory(*args,**kw)
                saved.update(result[0])
                return result
            replace(n,'call_inventory',collect)
            original=n.launcher_tree_owners
            def owners(creators,external,decisions,operations,**kw):
                known={j:v for j,v in creators.items() if v[1].get('job') is None}
                imgs={o['launcher_image']:o for o in operations if o.get('launcher_image')}
                worker_decisions=[r for r in decisions if imgs.get(r.get('exec'),{}).get('job') is not None]
                worker_ids={id(r) for r in worker_decisions}
                direct=[d for d in decisions if id(d) not in worker_ids]
                alloc,steps=original(known,external,direct,operations,**kw)
                clocks=[o['realtime_min_ns']-o['at'] for o in operations if o['host']==n.ROOT and o.get('realtime_min_ns')]
                def guess(op):
                    if name!='time-guess' or not clocks or not op.get('realtime_min_ns'):return []
                    at=op['realtime_min_ns']-min(clocks)
                    matches=[c for c,w in saved.items() if w.get('dispatch_ns') is not None and
                             w.get('returned_ns') is not None and w['dispatch_ns']<=at<=w['returned_ns']]
                    return matches if len(matches)==1 else []
                for j,(_,op) in creators.items():
                    if op.get('job') is not None:alloc[j]=guess(op)
                for d in worker_decisions:
                    val=guess(imgs[d['exec']]) if d['status']=='unique' else []
                    d['calls']=val
                    if d['edge']=='step':steps[str(d['job']),str(d['step'])]=val
                    elif d['edge']=='allocation':alloc[str(d['job'])]=val
                return ({j:v for j,v in alloc.items() if v},{j:v for j,v in steps.items() if v})
            replace(n,'launcher_tree_owners',owners)
            printed=n.printed_submissions
            def projected(native,operations,links,failures,jobs=()):
                # The Q3 projection has its own in-job E1 inheritance path,
                # including never-allocated jobs. Apply the same mask there.
                direct=printed(native,operations,links,failures,jobs)
                for job,proofs in native.items():
                    if len(proofs)!=1 or proofs[0][0] is None:continue
                    direct.pop(job,None)
                    if name=='time-guess' and len(links.get(job,[]))==1 and not failures:
                        scope,(ctx,image,output)=proofs[0]
                        matches=[o for o in operations if o.get('job')==scope and o.get('operation')=='exec'
                                 and o.get('filename')=='/usr/bin/sbatch' and o['host']==ctx.source_host and
                                 o['boot']==ctx.boot_id and o['pid']==image.tgid and o['at']==image.boot_ns]
                        if len(matches)==1:
                            direct[job]=dict(call=links[job][0],evidence=[matches[0]['evidence']])
                return direct
            replace(n,'printed_submissions',projected)
        elif name!='intact':raise ValueError(name)
        yield


def run(slot,queries,label,variant):
    from src.ambit import isc_campaign_v4_normalize as n
    from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
    from src.ambit.isc_q3_empty_execution import execution_witnesses,project_answers
    from export_unit import prediction
    root=Path('/nfshome/ambit-round1-sealed')/slot
    m=json.loads((root/'manifest.json').read_bytes())
    d=n.normalize(root,m,operator_journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl',
        checker_root=Path('/var/lib/ambit-option-b'),submission_directories={
        j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1] for j in m['jobs']
        if (root/'scheduler'/(j+'.workdir')).is_file()})
    transcript=json.loads((root/'journal/hermes-outcome.json').read_bytes())
    project_answers(d['question_units'],execution_witnesses(d['calls'],transcript['messages']))
    scores=score([u for u in d['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)['rows']
    _,snap=n.scheduler_inventory(root,m)
    evidence=n.retained(root,m,'operator/launcher-evidence.json',{})
    data=dict(rows=[r for r in scores if r['view']=='AMBIT'], operations=[r for r in d['operations'] if n.source_view(r,'AMBIT',d['calls'])],
              jobs=d['jobs'],bindings=d['bindings'],receipts=evidence.get('receipts',[]),allocation_sessions={
              j:[dict(host=s['host'],sid=s['alloc_sid']) for s,_ in records if s['uid']==39200065] for j,records in snap.items()})
    return {key:prediction('AMBIT',key,q,data,Path('/nfshome/ambit-projects')/label) for key,q in queries.items()}


def main():
    load()
    plan=json.loads((HERE/'plan.json').read_bytes())
    supplementary=sys.argv[1:]==['--complete-inheritance']
    dest=HERE/('projection-outputs' if supplementary else 'outputs')
    dest.mkdir(exist_ok=True)
    for row in plan:
        out=dest/(row['slot']+'.json')
        if out.exists():continue
        predictions={}
        for name in (('inheritance','time-guess') if supplementary else VARIANTS):
            try:
                with intervention(name):
                    predictions[name]=run(row['slot'],row['queries'],row['label'],name)
            except Exception as exc:
                raise RuntimeError((row['slot'],name)) from exc
        temp=out.with_suffix('.partial')
        temp.write_text(json.dumps(predictions))
        temp.replace(out)

if __name__=='__main__':main()
