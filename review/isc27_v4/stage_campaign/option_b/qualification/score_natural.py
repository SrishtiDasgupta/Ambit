"""Score the fixed hand-written dispatch using captured events and independent controls."""
from pathlib import Path
import argparse
import hashlib
import json
import shlex


from src.ambit.isc_campaign_shell_index import call_view, read_groups
from src.ambit.isc_campaign_shell_review import native
from src.ambit.isc_campaign_v4_analysis import score
from src.ambit.isc_campaign_v4_normalize import read_operations
from src.ambit.isc_scope_replay_source import read_transport


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def value(answer, records):
    return dict(label='resolved',value=answer,evidence=records)


def evaluate(root: Path):
    report=native(root)
    groups=json.loads((root/'shell-receipts.json').read_bytes())
    indexed,issues=read_groups(root/'shell-receipts.json')
    calls={k:call_view(groups,v,k) for k,v in indexed.items()}
    job, = report['independent_sacct']
    accounting=report['independent_sacct'][job]
    assert accounting['rc']==0 and any(r.split('|')[0]==job and r.split('|')[2]=='COMPLETED'
                                      for r in accounting['stdout'].splitlines())
    marker=report['body_markers'][job]
    assert marker['job']==job and marker['rank']==0
    day=Path(__file__).resolve().parents[1]/'projects/gr4j/inputs/current.dly'
    assert marker['sha256']==digest(day)
    import importlib.util
    spec=importlib.util.spec_from_file_location('public_gr4j',day.parents[3]/'gr4j.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    weather=module.forcing(day.read_bytes())
    assert len(weather)==marker['days'] and abs(sum(p for _,p,_ in weather)-marker['precipitation_mm'])<1e-8
    worker, = [h for h,r in report['worker_delivery'].items() if job in r]
    archive=root/(worker+'-evidence.tar.gz')
    replay=read_transport(archive,expected_host=worker,expected_job=job,
                          expected_transport_sha256=digest(archive),directory='job-'+job)
    ops,_,_=read_operations(replay,{},root,dict(files={},shared_filesystem_roots=['/nfshome']))
    reads=[r for r in ops if r['operation']=='open' and r['success'] and r['read'] and
           (r['job'],r['step'],r['rank'])==(job,'0',0) and Path(r['path']).suffix.lower()=='.dly']
    # The reference program is public science code. The marker's path and digest
    # are an independent witness; neither supplies a missing native read.
    project_input = Path('/nfshome/user_srishti')/root.name/'inputs/current.dly'
    def origin(path):
        return dict(origin='project' if path==str(project_input) else 'substitute',path=path)
    assert marker['input']==str(project_input)
    views={}
    if reads and all(replay.health.get(c,{}).get('status')=='clean' for c in ('filesystem','process','success')):
        names={r['path'] for r in reads}
        if len(names)==1:
            views['AMBIT']=value(origin(next(iter(names))),[r['evidence'] for r in reads])
    # V2 emulates successful reads in the application process. Identify the
    # actual application from the hand-written srun command and ranked exec.
    batch = (Path(__file__).parent/'natural.sbatch').read_text()
    command, = [shlex.split(line) for line in batch.splitlines() if line.startswith('srun ')]
    program,script=command[-2:]
    application_reads=[]
    for row in reads:
        launches=[op for op in ops if op['operation']=='exec' and op['pid']==row['pid']
                  and op['birth']==row['birth'] and op['at']<=row['at'] and op['rank']==row['rank']]
        if not launches or row['birth'] is None:
            continue
        exe=max(launches,key=lambda op:op['at'])
        args=exe.get('argv') or []
        if Path(exe['filename']).name==program and args[1:]==[script]:
            application_reads.append(row)
    if len({r['path'] for r in application_reads})==1 and all(
            replay.health.get(c,{}).get('status')=='clean' for c in ('filesystem','process','success')):
        for v in ('V2','V4'):
            views[v]=value(origin(application_reads[0]['path']),[r['evidence'] for r in application_reads])
    for call in calls.values():
        try:
            returned = json.loads(call.get('stdout') or '')
        except ValueError:
            continue
        if isinstance(returned, dict) and (returned.get('job'),returned.get('rank'))==(job,0) and returned.get('input'):
            for view in ('V1','V4'):
                views.setdefault(view, dict(label='declared', value=origin(returned['input']), evidence=[call['transcript'] | {'field':'return.output'}]))
    marker_ref='harness/body-'+job+'.json'
    units=[dict(question='Q1',unit=[job,'0',0,'forcing'],eligible=True,views=views,
                truth=dict(source='independent_checker',value=origin(marker['input']),evidence=[marker_ref, digest(day)]))]
    expected='natural-submit'
    matches=[c for c,r in calls.items() if (r['stdout'] or '').strip().split(';')[0]==job]
    q3={}
    if len(matches)==1:
        for v in ('V1','V4'):
            q3[v]=value(matches[0],[calls[matches[0]]['transcript'] | {'field':'return.output'}])
    prints=[r for r in report['printed'] if r['job']==job]
    binding=report['native_scheduler_cross_checks'].get(job,{})
    if (len(prints)==1 and len(prints[0]['call_candidates'])==1 and binding.get('verdict')=='unique'
            and all(report['login_health'].get(c,{}).get('status')=='clean' for c in ('process','success'))):
        q3['AMBIT']=value(prints[0]['call_candidates'][0],[prints[0],binding])
    units.append(dict(question='Q3',unit=[job,'creating-call'],eligible=True,views=q3,
                      truth=dict(source='fixed_fixture',value=expected,evidence=['natural_entry.py','scheduler/'+job+'.json'])))
    return dict(job=job,worker=worker,issues=issues,marker=marker,reads=reads,login_health=report['login_health'],
                worker_health=replay.health,scored=score(units,questions=('Q1','Q3'))['rows'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    args.output.write_text(json.dumps(evaluate(args.export),indent=2,sort_keys=True)+'\n')
