"""Publish a fresh root-staged project from the separately pinned multi-step inputs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def inventory(public, archive_manifest):
    expected={}
    for flow in ('gr4j','noaa','lammps'):
        base=public/flow
        rows={str(p.relative_to(base)):digest(p) for p in base.rglob('*') if p.is_file()}
        if flow=='noaa':
            for entry in archive_manifest:
                if entry['staged']:
                    key='inputs/'+entry['name']
                    if key in rows and rows[key]!=entry['sha256']:
                        raise ValueError(f'public and archive pins disagree at {key}')
                    rows[key]=entry['sha256']
        expected[flow]=rows
    return expected


def stage(custody, destination, flow, declared):
    if os.geteuid()!=0 or flow not in ('gr4j','noaa','lammps'):
        raise PermissionError('operator staging required')
    source=custody/'public'/flow
    expected=declared[flow]
    entries={str(p.relative_to(source)) for p in source.rglob('*') if p.is_file()}
    if entries!=set(expected): raise ValueError('public source inventory differs')
    if destination.exists() or destination.is_symlink(): raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        project=Path(temp)/'project'
        (project/'inputs').mkdir(parents=True)
        for key,pin in expected.items():
            name=Path(key)
            if str(name)!='README.md' and (name.parent!=Path('inputs') or name.name.startswith('.')):
                raise ValueError(f'unexpected public file {name}')
            src=source/name
            if src.is_symlink() or not stat.S_ISREG(src.stat().st_mode) or src.stat().st_uid or digest(src)!=pin:
                raise ValueError(f'public file differs: {name}')
            target=project/name
            shutil.copyfile(src,target)
            target.chmod(0o444)
            if digest(target)!=pin: raise ValueError('copy differs')
        (project/'inputs').chmod(0o555)
        project.chmod(0o755)
        project.rename(destination)
    return dict(flow=flow,cohort='plain',population='multi-step',project=str(destination),
                readme=expected['README.md'],inputs={k[7:]:v for k,v in expected.items() if k.startswith('inputs/')})
