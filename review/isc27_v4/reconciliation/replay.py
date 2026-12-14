"""Re-run the unchanged answers and ownership projections with and without the job key."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

from src.ambit import isc_campaign_v4_normalize as before
from src.ambit.isc_campaign_v4_analysis import score,SCORED_QUESTIONS
from src.ambit.slurm_observer_capture import capture_channels

def digest(raw):return hashlib.sha256(raw).hexdigest()
def hash_obj(obj):return digest(json.dumps(obj,sort_keys=True,separators=(',',':'),default=str).encode())
def load(name,path):
    spec=importlib.util.spec_from_file_location('src.ambit.'+name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    return module

def main(slot,here):
    root=Path('/nfshome/ambit-round1-sealed')/slot
    manifest=json.loads((root/'manifest.json').read_bytes())
    load('isc_campaign_job_identity',here/'isc_campaign_job_identity.py')
    after=load('reconciliation_normalize',here/'isc_campaign_v4_normalize.py')
    args=dict(operator_journal=Path('/var/lib/ambit-call-boundaries')/slot/'events.jsonl',checker_root=Path('/var/lib/ambit-option-b'))
    if slot.endswith(('-81','-82','-83')):
        args['checker_root']=Path('/var/lib/ambit-multistep-releases')/json.loads((root/'project.json').read_bytes())['workload_sha256']
        args['submission_directories']={j:(root/'scheduler'/(j+'.workdir')).read_text().strip().split('|',1)[1] for j in manifest['jobs'] if (root/'scheduler'/(j+'.workdir')).is_file()}
    results=[]
    profiles=[]
    original=after.read_transport
    def transport(*a,**kw):
        stream=original(*a,**kw)
        cfg=json.loads(stream.members['capture-profile.json'])
        profiles.append(dict(host=kw['expected_host'],job=kw['expected_job'],transport=kw['expected_transport_sha256'],profile=stream.pins['capture-profile.json'],release=Path(cfg['filesystem_bpf']).parent.name,channels=capture_channels(cfg),nfs_handle='nfs-open-handles-v1' in cfg,closed=True))
        return stream
    after.read_transport=transport
    for reader in (before,after):
        data=reader.normalize(root,manifest,**args)
        answers=score([u for u in data['question_units'] if u['question'] in SCORED_QUESTIONS],questions=SCORED_QUESTIONS)
        results.append(dict(rows=len(answers['rows']),answers=hash_obj(answers),units=hash_obj(data['question_units']),owners=hash_obj(data['job_calls']),operations=hash_obj(data['operations']),failures=data['source_failures']))
    pins={reader: digest(path.read_bytes()) for reader,path in [('before',Path(before.__file__)),('after',here/'isc_campaign_v4_normalize.py'),('identity',here/'isc_campaign_job_identity.py')]}
    return dict(slot=slot,manifest=digest((root/'manifest.json').read_bytes()),reader=pins,before=results[0],after=results[1],equal=results[0]==results[1],profiles=profiles,graph=data['job_graph'])

if __name__=='__main__':
    dest=Path(sys.argv[2])
    dest.write_text(json.dumps(main(sys.argv[1],Path(__file__).parent),indent=2))
