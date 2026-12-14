"""Pack only pinned public inputs; keep checker and references in separate custody."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile


def build(archive, private, destination):
    project = Path(__file__).resolve().parents[1]
    manifest = json.loads((project/'operator/archive-manifest.json').read_bytes())
    records = {r['name']:r for r in manifest}
    if len(records)!=59 or sum(r['staged'] for r in records.values())!=55:
        raise ValueError('NOAA inventory differs')
    for name,r in records.items():
        data=(archive/name).read_bytes()
        if Path(name).name!=name or hashlib.sha256(data).hexdigest()!=r['sha256']:
            raise ValueError(name)
    with tarfile.open(destination,'x:gz') as package:
        package.add(project/'public','public')
        for name,r in records.items():
            if r['staged']:
                package.add(archive/name,'public/noaa/inputs/'+name)
        for flow in ('gr4j','noaa'):
            package.add(private/(flow+'.json'),flow+'.json')
        package.add(project/'operator/check.py','check.py')
        package.add(project/'operator/archive-manifest.json','archive-manifest.json')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('archive','private','destination'): parser.add_argument(key,type=Path)
    args=parser.parse_args()
    build(args.archive,args.private,args.destination)
