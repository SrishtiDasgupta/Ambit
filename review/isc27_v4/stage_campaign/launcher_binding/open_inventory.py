"""Extract launch generations from the qualification archives and frozen campaign packets."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.isc_launcher_replay import generations

here=Path(__file__).resolve().parent
repo=next(path for path in here.parents if (path/'.git').is_dir())
parser=argparse.ArgumentParser()
parser.add_argument('dataset',choices=['historical','f23uid02','f23uid03','f23uid04','f23uid05','f23uid06'])
args=parser.parse_args()
tags={}
if args.dataset=='historical':
    for packet in sorted(here.parent.glob('round*/**/packet.json')):
        meta=json.loads(packet.read_bytes())
        tags[meta['capture_tag']]=meta['archive_sha256']
else:
    tags[args.dataset]={}
rows=[]
for tag,pins in tags.items():
    for path in sorted((repo/'temp'/('isc-campaign-shell-'+tag)).glob('*-evidence.tar.gz')):
        host=path.name.removesuffix('-evidence.tar.gz')
        pin=pins[path.name] if pins else hashlib.sha256(path.read_bytes()).hexdigest()
        with tarfile.open(path) as archive:
            dirs=[n.removesuffix('replay/success/events.jsonl').rstrip('/') for n in archive.getnames()
                  if n.endswith('replay/success/events.jsonl')]
        for directory in dirs:
            replay=read_transport(path,expected_host=host,expected_job=directory[4:] or None,
                                  expected_transport_sha256=pin,directory=directory)
            rows.extend(dict(r,tag=tag,archive_sha256=pin) for r in generations(replay))
dest=repo/'temp/launcher-receipt-build'
(dest/(args.dataset+'-generations.json')).write_text(json.dumps(rows,sort_keys=True))
for host in {r['host'] for r in rows}:
    names=sorted({o['path'] for r in rows if r['host']==host for o in r['opens'] if o['path']})
    (dest/(args.dataset+'-'+host+'.json')).write_text(json.dumps(names))
print(args.dataset,len(tags),len(rows))
