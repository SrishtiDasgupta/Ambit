"""Cross-check live job receipts, the deployed runtime, and prospective dispatch selection."""
import hashlib
import json
from pathlib import Path
from statistics import median
import importlib.util
from zipfile import ZipFile

import yaml
from jinja2.nativetypes import NativeEnvironment

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
POLICY = 'nfs-open-handles-v1'

def read(path):
    return json.loads(path.read_bytes())

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate():
    results = {}
    for trial in ('reconcile121401', 'reconcile121403'):
        cases = {p.stem: read(p) for p in (HERE/trial).glob('*.json')}
        base, left, right, different = (cases[k] for k in ('baseline','writer','reader','different'))
        assert left['host'] == base['host'] != right['host'] == different['host']
        assert left['identity'] == right['identity']
        assert left['identity'][:-1] == different['identity'][:-1]
        assert left['identity'][-1] != different['identity'][-1]
        assert len(left['identity'][-1]) == 64
        assert base['identity'] is base['sidecar'] is base['domain'] is None
        for case in cases.values():
            assert case['accounting'] == 'COMPLETED|0:0'
            assert case['channels'] == base['channels']
            assert case['timings']['opens'] == 1000
            assert len(case['capture']) == len(case['replay']) == 64
            if case['identity']:
                assert len(case['sidecar']) == len(case['domain']) == 64
        medians = {k:median(c['timings']['ns_per_open_close']) for k,c in cases.items()}
        results[trial] = dict(jobs={k:c['job'] for k,c in cases.items()},median_ns=medians,
                              delta_ns=medians['writer']-medians['baseline'])
    hosts = [read(p) for p in sorted((HERE/'hosts').glob('*.json'))]
    assert len(hosts) == 5 and all(x['collector_rc'] == x['actor']['rc'] == 0 for x in hosts)
    digests = {x['captures'][0]['sha256'] for x in hosts if len(x['captures'])==1}
    assert len(digests)==1 and all(len(x['captures'])==1 for x in hosts)
    results['host_sample'] = dict(hosts={x['host']:x['kernel'] for x in hosts},digest=digests.pop())
    overlay=read(HERE/'capture-overlay.json')
    assert sha(HERE/'runtime.pyz') == overlay['runtime_sha256']
    with ZipFile(HERE/'runtime.pyz') as runtime:
        assert runtime.testzip() is None
        for name in ('nfs_open_identity','isc_campaign_capture_release','slurm_observer_release','slurm_observer_capture','observer_capture_replay','observer_reconstructed_audit'):
            member='src/ambit/'+name+'.py'
            assert runtime.read(member)==(REPO/member).read_bytes()
    path = REPO/'review/isc27_v4/stage_campaign/final_freeze/deployment/final_control.py'
    spec = importlib.util.spec_from_file_location('final_control', path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    template = (REPO/'deploy/ansible/isc_campaign_shell_control.yml').read_text()
    play = yaml.safe_load(driver.render(template))[0]
    env = NativeEnvironment()
    env.filters.update({'bool':bool,'from_json':json.loads,'to_json':json.dumps,'combine':lambda a,b:{**a,**b}})
    env.globals['lookup']=lambda _,p:Path(p).read_text()
    artifact_list = next(t['loop'] for t in play['tasks'] if any(isinstance(v,dict) and v.get('leaf')=='runtime.pyz' for v in t.get('loop',[])))
    runtime_template=next(a['src'] for a in artifact_list if a['leaf']=='runtime.pyz')
    candidate=next(t['ansible.builtin.copy']['content'] for t in play['tasks'] if t.get('ansible.builtin.copy',{}).get('dest')=="{{ remote }}/candidate.json")
    for mode,params,selected in [('slot',dict(campaign_slot='scheduled'),True),('suite',dict(qualification_subset='name-independent'),True),('historical',{},False)]:
        context=dict(observer_stage='stage_f24',**params)
        actual=env.from_string(play['vars']['use_nfs_handles']).render(**context)
        assert actual is selected
        context.update(use_nfs_handles=actual,reconciliation=str(HERE.relative_to(REPO)),repo=str(REPO),
                       candidate_file='review/isc27_v4/stage_campaign/final_freeze/deployment/capture.json')
        result=env.from_string(candidate).render(**context)
        if isinstance(result,str): result=json.loads(result)
        runtime=REPO/env.from_string(runtime_template).render(**context)
        assert sha(runtime)==result['runtime_sha256'] and (POLICY in result)==selected
        results[mode]=dict(runtime=sha(runtime),selected=actual)
    return results

if __name__=='__main__':
    print(json.dumps(validate(),indent=2,sort_keys=True))
