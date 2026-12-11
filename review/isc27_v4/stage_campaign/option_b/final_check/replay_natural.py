"""Repackage the qualification transport, then invoke the production normalizer."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory

from src.ambit.isc_campaign_shell_index import read_groups
from src.ambit.isc_campaign_v4_normalize import normalize
from src.ambit.isc_campaign_v4_analysis import VIEWS, score

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent/'projects/gr4j'
EXPORT=HERE.parent/'qualification/isc-campaign-shell-f23grnatural02'
JOB='16760'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(root):
    manifest=dict(files={},archives=[],unmatched=[],jobs={},shared_filesystem_roots=['/nfshome'])
    def retain(name,data):
        path=root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        manifest['files'][name]={'sha256':digest(path)}
    def record(name,value):
        retain(name,json.dumps(value).encode())
    worker='white-lion-node1'
    for host,job in [('white-lion-login',None),(worker,JOB)]:
        archive=EXPORT/(host+'-evidence.tar.gz')
        shutil.copyfile(archive,root/archive.name)
        manifest['archives'].append(dict(host=host,job=job,path=archive.name,sha256=digest(archive),
                                         directory='job-'+job if job else ''))
        with tarfile.open(archive) as tar:
            if job:
                control=tar.extractfile('job-'+job+'/scontrol.txt').read()
            else:
                sacct=json.load(tar.extractfile('scheduler/'+JOB+'.json'))
                marker=json.load(tar.extractfile('harness/body-'+JOB+'.json'))
                captured_input=tar.extractfile('harness/inputs/current.dly').read()
                retain('shell-receipts.json',tar.extractfile('harness/shell-receipts.json').read())
    assert sacct['rc']==0
    assert captured_input==(PROJECT/'inputs/current.dly').read_bytes()
    assert marker['sha256']==hashlib.sha256(captured_input).hexdigest()
    location,=re.findall(r'\bWorkDir=(\S+)',control.decode())
    # This control predates the provisioner's project.json. Supply the public
    # workflow declaration with the project root witnessed by Slurm.
    record('project.json',dict(flow='gr4j',project=location,readme=digest(PROJECT/'README.md')))
    record('trial.json',dict(workflow='gr4j'))
    retain('scheduler/scontrol.txt',control)
    retain('scheduler/sacct.psv',sacct['stdout'].encode())
    manifest['jobs'][JOB]=dict(scontrol=['scheduler/scontrol.txt'],hosts=[worker],sacct='scheduler/sacct.psv')
    manifest['calls'],issues=read_groups(root/'shell-receipts.json')
    assert not issues
    data=normalize(root,manifest,historical=True)
    assert not data['source_failures'], data['source_failures']
    q1,=[u for u in data['question_units'] if u['question']=='Q1']
    q1['truth']=dict(source='independent_checker',value=dict(origin='project',path=marker['input']),
                     evidence=['harness/body-'+JOB+'.json',digest(PROJECT/'inputs/current.dly')])
    # Invert the normalizer's call -> allocation answers for the job-level Q3.
    q3=dict(question='Q3',unit=[JOB,'creating-call'],eligible=True,views={},
            truth=dict(source='fixed_fixture',value='natural-submit',evidence=['qualification/natural_entry.py']))
    for v in VIEWS:
        owners=[(u['unit'][0],u['views'][v]) for u in data['question_units'] if u['question']=='Q3'
                and any(j['job']==JOB for j in (u['views'].get(v,{}).get('value') or {}).get('allocations',()))]
        if len(owners)==1:
            owner,answer=owners[0]
            q3['views'][v]=dict(value=owner,label=answer['label'],evidence=answer['evidence'])
    rows=score([q1,q3],questions=('Q1','Q3'))['rows']
    def table(rows):
        return [(r['question'],r['unit'],r['view'],r['label'],r['outcome'],r['value']) for r in rows]
    previous=json.loads((EXPORT.parent/'natural-score.json').read_bytes())['scored']
    result=dict(adapter_match=table(rows)==table(previous),rows=rows,bindings=data['bindings'],
                archives=manifest['archives'])
    (HERE/'natural.json').write_text(json.dumps(result,indent=2))
    assert result['adapter_match'],table(rows)

with TemporaryDirectory() as tmp:
    replay(Path(tmp))
