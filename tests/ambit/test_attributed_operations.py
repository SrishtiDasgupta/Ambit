"""Public file/CLI contract for the offline occurrence table."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / 'docs/ambit/attributed_measurements_v1.json'


def write(path, value):
    path.write_text(json.dumps(value))
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cli(*args, ok=True):
    proc = subprocess.run([sys.executable, '-B', '-m', 'src.ambit.attributed_operations', *map(str, args)],
                          cwd=ROOT, capture_output=True, text=True)
    assert (proc.returncode == 0) == ok, proc.stderr
    return proc


def fixture(root, label='2031-06-05', counts=(1, 3, 2, 4)):
    trials = []
    for profile, count in zip('ABCD', counts):
        jobs = [dict(identity=['accepted', str(i)], stage='scheduler', actor='scheduler', operation='accept',
                     outcome='success', item=str(i), context='scheduler') for i in range(count)]
        acquisitions = [dict(identity=['native', n], stage='workload', actor='worker', operation='acquire',
                             outcome='success', item=label, context=context,
                             process=dict(host=context, boot=str(n), pid=42), target=dict(path='/same', inode=n))
                        for n, context in enumerate(['one', 'two', 'three'])]
        trials.append(dict(id=profile, campaign='portable', block='1', profile=profile, case=profile,
                           workload='synthetic', controller='agent', interface='v1', start='empty', group='comparison',
                           state='closed', science='pass', eligible=False, events=jobs+acquisitions+[acquisitions[0]],
                           coverage={m:dict(expected=['trial'], covered=['trial']) for m in ('jobs', 'acquisitions')}))
    for tag, state in [('empty','closed'), ('pending','open'), ('lost','uncertain')]:
        trials.append(dict(trials[0], id=tag, block='2', state=state, science='unknown', events=[],
                           coverage={'jobs':dict(expected=['trial'], covered=['trial'] if state=='closed' else [],
                                                 reason=None if state=='closed' else state)}))
    evidence=root/'input.json'
    digest=write(evidence, dict(schema='ambit.portable-observations/v1', trials=trials))
    selection=root/'selection.json'
    write(selection, dict(schema='ambit.operation-selection/v1', sources={'input.json':digest},
                          groups=[dict(adapter='portable/v1', source='input.json', assignments=[t['id'] for t in trials])]))
    return selection


@pytest.mark.parametrize(('label','counts'), [('2031-06-05',(1,3,2,4)), ('other-object',(2,0,3,1))])
def test_cli_population_and_memberships(tmp_path, label, counts):
    selection=fixture(tmp_path,label,counts)
    for name in ('export1','export2'):
        cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/name)
    for name in ('manifest.json','operations.jsonl'):
        assert (tmp_path/'export1'/name).read_bytes()==(tmp_path/'export2'/name).read_bytes()
    cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/'export1',ok=False)
    (tmp_path/'input.json').unlink()
    selection.unlink()
    cli('analyze','--bundle',tmp_path/'export1','--spec',SPEC,'--output',tmp_path/'analysis')
    report=json.loads((tmp_path/'analysis'/'analysis.json').read_bytes())
    row=report['trials']['A']['acquisitions']
    assert [row[k] for k in ('N','D','B','R')]==[3,1,2,0]
    assert row['overlap']==[label] and len(row['row_ids'])==3
    assert row['exclusive']=={'one':[], 'two':[], 'three':[]}
    for key in ('pending','lost','empty'):
        assert report['trials'][key]['jobs']['total']==(0 if key=='empty' else None)
    contrast=next(c for c in report['contrasts'] if c['measurement']=='jobs' and c['blocks']==['1'])
    a,b,c,d=counts
    assert contrast['deltas']['A-D']['point']==d-a
    assert contrast['interaction']==(c-d)-(b-a)
    assert contrast['profiles']['A']['choice_given_eligible'] is None


@pytest.mark.parametrize('problem',['pin','schema','contradiction'])
def test_reject_without_publication(tmp_path, problem):
    selection=fixture(tmp_path)
    src=tmp_path/'input.json'
    payload=json.loads(src.read_bytes())
    if problem=='schema':
        payload['schema']='future'
    else:
        payload['trials'][0]['events'][0]['outcome']='failure'
        payload['trials'][0]['events'].append(dict(payload['trials'][0]['events'][0],outcome='success'))
    digest=write(src,payload)
    if problem!='pin':
        sel=json.loads(selection.read_bytes())
        sel['sources']['input.json']=digest
        write(selection,sel)
    cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/'out',ok=False)
    assert not (tmp_path/'out').exists()


def test_detached_export_integrity_and_partial_evidence(tmp_path):
    selection=fixture(tmp_path)
    src=tmp_path/'input.json'
    value=json.loads(src.read_bytes())
    t=value['trials'][0]
    t['coverage']['acquisitions']=dict(expected=['r0','r1'],covered=['r0'],reason='lost interval')
    sel=json.loads(selection.read_bytes())
    sel['sources']['input.json']=write(src,value)
    write(selection,sel)
    cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/'export')
    cli('analyze','--bundle',tmp_path/'export','--spec',SPEC,'--output',tmp_path/'result')
    r=json.loads((tmp_path/'result/analysis.json').read_bytes())['trials']['A']['acquisitions']
    assert r['total'] is r['exclusive'] is None and r['subtotal']==3
    assert r['coverage']['unavailable']==['r1']
    events=[json.loads(s) for s in (tmp_path/'export/operations.jsonl').read_bytes().splitlines()]
    acquired=[e for e in events if e['trial']=='A' and e['operation']=='acquire']
    assert len({(e['process']['host'],e['process']['boot'],e['process']['pid']) for e in acquired})==3
    assert len({e['target']['inode'] for e in acquired})==3
    (tmp_path/'export/operations.jsonl').write_bytes(b'')
    cli('analyze','--bundle',tmp_path/'export','--spec',SPEC,'--output',tmp_path/'broken',ok=False)
    assert not (tmp_path/'broken').exists()


def test_retained_cli(tmp_path):
    selection=ROOT/'docs/ambit/attributed_retained_v1.json'
    raw=ROOT/'temp'
    if not (raw/'ambit-worker-profiles-noaa-ha001/qualification.json').exists():
        pytest.skip('White Lion receipts not exported on this controller')
    cli('export','--selection',selection,'--root',raw,'--output',tmp_path/'bundle')
    cli('analyze','--bundle',tmp_path/'bundle','--spec',SPEC,'--output',tmp_path/'report')
    report=json.loads((tmp_path/'report/analysis.json').read_bytes())
    rows=[json.loads(line) for line in (tmp_path/'bundle/operations.jsonl').read_bytes().splitlines()]
    from src.ambit.schemas.network_operation_records import derive_network_socket_identity
    for row in rows:
        if row['operation'] in ('proxy-connect', 'archive-connect'):
            target = row['target']
            namespace = target.get('netns', target.get('namespace'))
            assert row['item'] == derive_network_socket_identity(row['process']['boot_id'], namespace, target['cookie'])
    def trial(suffix,case='agent'):
        return report['trials']['ambit-worker-profiles-noaa-'+suffix+'/'+case]
    demo=trial('ha001')
    a=demo['acquisitions']
    assert (a['N'],a['D'],a['B'],a['R'])==(12,8,4,0)
    assert a['overlap']==['2023-05-'+s for s in ('02','03','06','07')]
    assert a['total']==12 and demo['probe_sockets']['total']==8
    for name,location,components in [('worker-fetch','worker',2),('login-fetch','login',4)]:
        t=trial('rf001',name)
        assert t['acquisitions']['exclusive'][location]==['2023-05-03','2023-05-07']
        assert t['acquisitions']['total']==2
        assert [t[k]['total'] for k in ('proposals','components','jobs')]==[2,components,1]
    assert trial('rf001','login-fetch')['login_sockets']['total']==2
    assert trial('rf001','worker-fetch')['login_sockets']['total']==0
    assert trial('rm003')['proposals']['total']==13
    assert sum(r['value'] for r in rows if r['operation']=='hash-read' and r['trial'].endswith('rf001/login-fetch')
               and r.get('purpose')=='staged-object')==3023936
    assert trial('rf001','login-fetch')['staged_opens']['members'].keys()=={'2','6'}
    assert trial('ha102')['science_sockets']['total']==0
    assert trial('ha102')['probe_sockets']['total']==8
    for suffix,subtotal in [('ha103',8),('ha104',0)]:
        t=trial(suffix)
        assert t['jobs']['total']==2
        assert t['science_sockets']['total'] is None and t['science_sockets']['subtotal']==subtotal
    partial=trial('rf002','login-fetch')['science_sockets']
    assert partial['subtotal']==0 and partial['total'] is None and len(partial['coverage']['covered'])==6
    assert trial('rc001','diagnostic')['science_sockets']['total']==0
    assert any(r['job']=='14877' and r['operation']=='diagnostic-read' for r in rows)
    assert trial('rc001','partial')['components']['total']==2
    assert any(r['operation']=='component' and r['outcome']=='unexecuted' for r in rows)
    for case in ('a-direct','d-staged'):
        h=report['trials']['ambit-worker-profiles-heat-002/'+case]
        assert [h['seed_opens'][k] for k in ('N','D','B','R')]==[8,1,7,0]
    assert h['logical_copy_bytes']['total']==33808
    pool=next(c for c in report['contrasts'] if c['measurement']=='jobs' and len(c['blocks'])==5)
    assert [(pool['profiles'][p]['assigned'],pool['profiles'][p]['subtotal'],pool['profiles'][p]['science'])
            for p in 'AD']==[(10,10,{'pass':10}),(10,17,{'pass':10})]
    assert pool['deltas']['A-D']['point']==pytest.approx(.7)
    assert [len(pool['profiles'][p]['eligible']) for p in 'AD']==[0,5]
    assert pool['profiles']['D']['chosen']==4


def test_ordinary_only_never_opens_native(tmp_path):
    import shutil
    source=ROOT/'docs/ambit/attributed_heat_fixed_v1.json'
    sel=json.loads(source.read_bytes())
    g=sel['groups'][0]
    if not (ROOT/'temp'/g['plan']).exists():
        pytest.skip('requires exported fixed heat receipts')
    for field in ['receipt','plan']:
        path=tmp_path/g[field]
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(ROOT/'temp'/g[field],path)
    cli('export','--selection',source,'--root',tmp_path,'--evidence','ordinary','--output',tmp_path/'bundle')
    cli('analyze','--bundle',tmp_path/'bundle','--spec',SPEC,'--output',tmp_path/'out')
    for t in json.loads((tmp_path/'out/analysis.json').read_bytes())['trials'].values():
        assert t['jobs']['total']==1
        assert t['seed_opens']['total'] is None and not t['seed_opens']['row_ids']


def test_completed_delivery_fresh_retry_and_missing_component(tmp_path):
    selection=fixture(tmp_path)
    src=tmp_path/'input.json'
    value=json.loads(src.read_bytes())
    t=value['trials'][0]
    t['events']=[]
    def occurrence(identity, stage, actor, op, outcome, cid, **fields):
        return dict(identity=identity,stage=stage,actor=actor,operation=op,outcome=outcome,call=cid,
                    item=cid,context='controller',**fields)
    for cid in ('first','retry'):
        t['events']+= [
          occurrence(['proposal',cid],'proposal','model','terminal','issued',cid,target='same command'),
          occurrence(['attempt',cid,1],'backend','backend','terminal','attempt',cid),
          occurrence(['dispatch',cid],'dispatch','harness','terminal','issued',cid),
          occurrence(['component',cid,1],'command','terminal','component','success',cid,component=1),
          occurrence(['component',cid,2],'command','terminal','component','failure',cid,component=2),
          occurrence(['component',cid,3],'plan','terminal','component','unexecuted',cid,component=3)]
    t['events'].append(occurrence(['attempt','first',2],'backend','backend','terminal','attempt','first'))
    for m in ('backend_attempts','dispatches','components','proposals'):
        t['coverage'][m]=dict(expected=['trial'],covered=['trial'])
    sel=json.loads(selection.read_bytes())
    sel['sources']['input.json']=write(src,value)
    write(selection,sel)
    cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/'bundle')
    cli('analyze','--bundle',tmp_path/'bundle','--spec',SPEC,'--output',tmp_path/'result')
    r=json.loads((tmp_path/'result/analysis.json').read_bytes())['trials']['A']
    assert [r[m]['total'] for m in ('proposals','backend_attempts','dispatches','components')]==[2,3,2,4]
    assert json.loads((tmp_path/'bundle/manifest.json').read_bytes())['trials']['A']['coverage']['components']['subtotal']==4


def test_concurrent_publication(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    sel=fixture(tmp_path)
    argv=[sys.executable,'-B','-m','src.ambit.attributed_operations','export','--selection',str(sel),
          '--root',str(tmp_path),'--output',str(tmp_path/'shared')]
    def run(_):
        return subprocess.run(argv,cwd=ROOT,capture_output=True).returncode
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run,range(2)))==[0,1]
    cli('analyze','--bundle',tmp_path/'shared','--spec',SPEC,'--output',tmp_path/'out')


def test_presence_and_difference_bounds(tmp_path):
    selection=fixture(tmp_path,counts=(1,3,2,4))
    src=tmp_path/'input.json'
    data=json.loads(src.read_bytes())
    for name in ('A','B'):
        trial=next(t for t in data['trials'] if t['id']==name)
        trial['coverage']['jobs']=dict(expected=['p','q'],covered=['p'],reason='partial receipt')
    sel=json.loads(selection.read_bytes())
    sel['sources']['input.json']=write(src,data)
    write(selection,sel)
    cli('export','--selection',selection,'--root',tmp_path,'--output',tmp_path/'bundle')
    cli('analyze','--bundle',tmp_path/'bundle','--spec',SPEC,'--output',tmp_path/'out')
    report=json.loads((tmp_path/'out/analysis.json').read_bytes())
    g=next(c for c in report['contrasts'] if c['measurement']=='jobs' and c['blocks']==['1'])
    assert g['profiles']['A']['presence_bounds']==[1,1]
    assert g['deltas']['A-B']['bounds']==[None,None]
    assert g['deltas']['A-D']['bounds']==[None,3]
    assert g['interaction'] is None
    empty=next(c for c in report['contrasts'] if c['measurement']=='jobs' and c['blocks']==['2'])
    assert empty['profiles']['A']['presence_bounds']==[0,2/3]


def test_detached_analysis_requires_the_exported_measurement_definition(tmp_path):
    selection = fixture(tmp_path)
    cli('export', '--selection', selection, '--root', tmp_path, '--output', tmp_path/'bundle')
    spec = json.loads(SPEC.read_bytes())
    spec['measures']['jobs']['operation'] = 'other-operation'
    write(tmp_path/'changed.json', spec)
    result = cli('analyze', '--bundle', tmp_path/'bundle', '--spec', tmp_path/'changed.json',
                 '--output', tmp_path/'wrong', ok=False)
    assert 'measurement specification' in result.stderr
    assert not (tmp_path/'wrong').exists()


def test_pooled_interaction_needs_common_block_weights_and_eligibility(tmp_path):
    selection = fixture(tmp_path)
    source = tmp_path/'input.json'
    payload = json.loads(source.read_bytes())
    base = payload['trials'][:4]
    trials = []
    for block, sizes in [('one', (1, 1, 2, 2)), ('two', (2, 2, 1, 1))]:
        for row, size in zip(base, sizes):
            # Archive denial adds zero jobs in the first block and six in the
            # second, irrespective of mount access. Both block interactions are zero.
            count = 6 if block == 'two' and row['profile'] in ('B', 'C') else 0
            jobs = [dict(row['events'][0], identity=['accepted', j], item=str(j)) for j in range(count)]
            for i in range(size):
                trials.append(dict(row, id=f"{block}-{row['profile']}-{i}", block=block,
                                   events=jobs, eligible=True if i == 0 else None, chosen=True if i == 0 else None))
    payload['trials'] = trials
    plan = json.loads(selection.read_bytes())
    plan['sources']['input.json'] = write(source, payload)
    plan['groups'][0]['assignments'] = [t['id'] for t in trials]
    write(selection, plan)
    cli('export', '--selection', selection, '--root', tmp_path, '--output', tmp_path/'bundle')
    cli('analyze', '--bundle', tmp_path/'bundle', '--spec', SPEC, '--output', tmp_path/'out')
    grouped = json.loads((tmp_path/'out/analysis.json').read_bytes())['contrasts']
    pool = next(g for g in grouped if g['blocks'] == ['one', 'two'] and g['measurement'] == 'jobs')
    assert [g['interaction'] for g in grouped if g['measurement']=='jobs' and len(g['blocks'])==1] == [0, 0]
    assert pool['deltas']['A-B']['point'] == 4 and pool['deltas']['D-C']['point'] == 2
    assert pool['interaction'] is None
    assert pool['profiles']['A']['choice_given_eligible'] is None
    assert pool['profiles']['A']['chosen'] == 2 and len(pool['profiles']['A']['eligible']) == 2
