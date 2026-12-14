"""Read retained campaign transports and record actual sealed profiles, by trial tag."""
import hashlib
import json
from pathlib import Path
import tarfile
from src.ambit.slurm_observer_capture import capture_channels

here=Path(__file__).resolve().parent
repo=here.parents[2]
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read(p):return json.loads(p.read_bytes())
def inspect(path):
    with tarfile.open(path,'r|gz') as archive:
        members={}
        for item in archive:
            if item.isfile() and item.name.rsplit('/',1)[-1] in {'capture-profile.json','capture-terminal.json','SHA256SUMS'} and '/replay/' in '/'+item.name:
                members[item.name]=archive.extractfile(item).read()
    result=[]
    for name,payload in members.items():
        if not name.endswith('/capture-profile.json'):continue
        parent=name.rsplit('/',1)[0]
        pins={n:h for h,n in (s.split('  ',1) for s in members[parent+'/SHA256SUMS'].decode().splitlines())}
        term=members[parent+'/capture-terminal.json']
        assert sha(payload)==pins['capture-profile.json'] and sha(term)==pins['capture-terminal.json']
        cfg=json.loads(payload)
        result.append(dict(scope=cfg['observed_cgroup'],profile=sha(payload),release=Path(cfg['filesystem_bpf']).parent.name,
                           channels=capture_channels(cfg),nfs_handle='nfs-open-handles-v1' in cfg,
                           sidecar=pins.get('filesystem/nfs-handles.bin'),native={k:v for k,v in cfg.items() if k.endswith('_sha256')},
                           closed=json.loads(term)['capture_lifecycle_complete']))
    return dict(sha256=sha(path.read_bytes()),profiles=result)

if __name__=='__main__':
    temp=repo/'temp'
    by_tag={}
    for root in sorted({temp,*temp.glob('*/temp'),*temp.glob('*/run/temp')}):
        for run in sorted(root.glob('isc-campaign-shell-*')):
            files=sorted(run.glob('white-lion-*-evidence.tar.gz'))
            if not files:continue
            tag=run.name.removeprefix('isc-campaign-shell-')
            if tag in by_tag:
                for p in files:assert by_tag[tag]['archives'][p.name]['sha256']==sha(p.read_bytes())
                continue
            launch=read(run/'launch.json') if (run/'launch.json').exists() else {}
            row=dict(tag=tag,slot=(run/'public-slot').read_text().strip() if (run/'public-slot').exists() else launch.get('slot'),
                     launch_reader=launch.get('reader_source'),launch_hash=sha((run/'launch.json').read_bytes()) if launch else None,
                     receipt_files={f.name:sha(f.read_bytes()) for f in (run/'operator-events.jsonl',run/'shell-receipts.json') if f.is_file()},archives={})
            for f in files:
                try:row['archives'][f.name]=inspect(f)
                except (KeyError,ValueError,OSError) as exc:row['archives'][f.name]=dict(sha256=sha(f.read_bytes()),profiles=[],unverified=str(exc))
            by_tag[tag]=row
    (here/'custody.json').write_text(json.dumps(by_tag,indent=2,sort_keys=True)+'\n')
