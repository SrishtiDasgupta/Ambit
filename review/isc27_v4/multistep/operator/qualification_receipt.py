"""Attest the three science qualifications and the files kept in private custody."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1<<20),b''):
            h.update(chunk)
    return h.hexdigest()


def receipt(custody,workspace):
    grades=json.loads((custody/'results.json').read_bytes())
    passed={row['workflow'] for row in grades if row['passed']}
    required={'gr4j','noaa','lammps'}
    if len(grades)!=3 or passed!=required: raise ValueError('incomplete scientific qualifications')
    private={}
    for name in ('check.py','gr4j.json','noaa.json','lammps-equilibrium.json','archive-manifest.json'):
        path=custody/name
        if path.is_symlink() or path.stat().st_uid or subprocess.run(
            ['runuser','-u','user_srishti','--','test','-r',str(path)]).returncode!=1:
            raise ValueError('private custody check failed for '+name)
        private[name]=digest(path)
    public=json.loads((custody/'public-inventory.json').read_bytes())
    for flow,files in public.items():
        project=custody/'public'/flow
        observed={str(p.relative_to(project)):digest(p) for p in project.rglob('*') if p.is_file()}
        if observed!=files: raise ValueError('public input or README differs: '+flow)
    return dict(qualification=grades,private_sha256=private,public_inventory_sha256=digest(custody/'public-inventory.json'),
                source_bundle_sha256=digest(custody/'source.tar.gz'),
                private_workspace_inaccessible=subprocess.run(
                    ['runuser','-u','user_srishti','--','test','-x',str(workspace)]).returncode==1)


if __name__=='__main__':
    data=receipt(*map(Path,sys.argv[1:]))
    if not data['private_workspace_inaccessible']: raise ValueError('qualification project remains visible')
    print(json.dumps(data,indent=2))
