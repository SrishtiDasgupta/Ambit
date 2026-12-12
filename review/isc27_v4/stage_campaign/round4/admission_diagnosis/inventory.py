"""Index retained final worker decisions and observed job archives, keeping missing decisions explicit."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import tarfile

here=Path(__file__).resolve().parent
repo=next(p for p in here.parents if (p/'.git').is_dir())
campaign=here.parents[1]
def read(p): return json.loads(p.read_bytes())
def write(name,value): (here/name).write_text(json.dumps(value,indent=2,sort_keys=True)+'\n')
slots={}
jobs=defaultdict(dict)
for packet in sorted(campaign.glob('round*/**/packet.json')):
    d=read(packet);tag=d['capture_tag']; slots[tag]=packet.parent.name
    for r in read(packet.parent/'window.json')['jobs']:
        jobs[tag][r['job']]=dict(state=r['state'],nodes=r['nodes'])
for q in (campaign/'qualification/attempts').glob('*/review.json'):
    tag=q.parent.name
    for j,r in read(q)['independent_sacct'].items():
        if j.isdigit() and r['stdout']:
            fields=r['stdout'].splitlines()[0].split('|')
            jobs[tag][j]=dict(state=fields[2],name=fields[1],nodes=fields[4])
rows=[];sources=[];missing=[]
for root in sorted((repo/'temp').glob('isc-campaign-shell-*')):
    if not root.is_dir(): continue
    tag=root.name.removeprefix('isc-campaign-shell-')
    paths=sorted(root.glob('white-lion-node*-evidence.tar.gz'))
    if not paths: missing.append(tag)
    for path in paths:
        host=path.name.split('-evidence')[0]
        with tarfile.open(path) as a:
            names=set(a.getnames())
            standalone=root/(host+'-qualification.json')
            raw=a.extractfile('qualification.json').read() if 'qualification.json' in names else standalone.read_bytes() if standalone.exists() else b'{}'
            d=json.loads(raw)
            sources.append(dict(tag=tag,host=host,archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                qualification_sha256=hashlib.sha256(raw).hexdigest() if raw!=b'{}' else None))
            flags=d.get('flagged',{})
            observed=d.get('observed',{})
            subsets={n.split('/')[0][4:] for n in names if n.startswith('job-')}
            for j in sorted(set(flags)|set(observed)|subsets):
                o=observed.get(j,{})
                if not o and 'job-'+j+'/qualification.json' in names:
                    o=json.load(a.extractfile('job-'+j+'/qualification.json'))
                decision=flags.get(j) or o.get('admission',{})
                row=dict(tag=tag,slot=slots.get(tag),job=j,host=host,reason=decision.get('reason'),
                         admitted=decision.get('admitted'),flagged=decision.get('flagged'),
                         worker_status=o.get('status'),worker_reason=o.get('reason'),
                         worker_process='job-'+j+'/replay/process/events.jsonl' in names,
                         worker_files='job-'+j+'/replay/filesystem/filesystem.raw' in names)
                rows.append(row)
write('workers.json',rows)
write('sources.json',dict(archives=sources,tags_without_worker_transport=missing))
write('jobs.json',{tag:dict(slot=slots.get(tag),jobs=d) for tag,d in jobs.items()} |
      {tag:dict(slot=slot,jobs={}) for tag,slot in slots.items() if tag not in jobs})
