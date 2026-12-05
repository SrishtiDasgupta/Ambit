"""Build the unprivileged Stage E science package from the three fixed controls."""
import base64
import hashlib
import io
import json
from pathlib import Path
import tarfile

from .isc_e_writer_review import load


def build(dest: Path) -> None:
    apps = {'noaa':('noaa-rf914','bundle.json'), 'lammps':('traj-t001','plan.json'),
            'gr4j':('ens-e912','plan.json')}
    files={}
    spec={}
    for route,(label,name) in apps.items():
        path=Path(f'temp/ambit-worker-profiles-{label}')/name
        d=load(path)
        root=route+'/contract/'
        for key in ('mount_probe.py','worker_policy.py','workflow.py','profile.py','profile_probe.py'):
            files[root+key]=d['files']['contract/'+key].encode()
        files[root+'science.py']=Path('src/ambit/isc_e2_science.py').read_bytes()
        spec[route]=dict(input_plan_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        if route=='noaa':
            spec[route].update(fixture_pins=d['fixture_pins'],object_pins=d['design']['inventory']['objects'])
            files['fixed_noaa.py']=Path('deploy/ansible/files/noaa_oisst_worker_profiles_fixed_v01.py').read_bytes()
        elif route=='gr4j':
            for key in ('ensemble_model.py','ensemble_science.py','forcing.json'):
                files[root+key]=d['files']['contract/'+key].encode()
            files['inputs/USW00014739.dly']=base64.b64decode(d['forcing'],validate=True)
            spec[route].update(forcing_sha256=d['forcing_sha256'],reference_sha256=d['reference_sha256'])
            if hashlib.sha256(files['inputs/USW00014739.dly']).hexdigest()!=d['forcing_sha256']:
                raise ValueError('E912 forcing digest differs')
            files['private/airgr-reference.json']=Path('temp/ambit-ensemble-fixture-001/private-reference.json').read_bytes()
            if hashlib.sha256(files['private/airgr-reference.json']).hexdigest()!=d['reference_sha256']:
                raise ValueError('independent airGR daily check differs')
        else:
            files[root+'worker.py']=d['files']['contract/worker.py'].encode()
            files['lammps/in-run.in']=d['files']['contract/in-run.in'].encode()
            files['inputs/system.data']=d['files']['public/system.data'].encode()
            spec[route].update(counts_sha256=d['counts_sha256'],contract=d['contract'],
                               initial_sha256=d['initial_sha256'],probe_url=d['probe_url'])
            if hashlib.sha256(files['inputs/system.data']).hexdigest()!=d['initial_sha256']:
                raise ValueError('T001 initial state differs')
            import ast
            shim=next(n for n in ast.parse(d['files']['driver.py']).body if isinstance(n,ast.Assign)
                      and any(isinstance(t,ast.Name) and t.id=='SHIM' for t in n.targets))
            files['lammps/shim.sh']=ast.literal_eval(shim.value).encode()
            files['private/trajectory_science.py']=d['files']['src/ambit/trajectory_science.py'].encode()
    for module in ('isc_e2_site_job','isc_e2_site_check'):
        files[module+'.py']=Path('src/ambit/'+module+'.py').read_bytes()
    files['private/airGR_1.7.6.tar.gz']=Path('temp/ambit-ensemble-fixture-001/airGR_1.7.6.tar.gz').read_bytes()
    files['spec.json']=json.dumps(spec,sort_keys=True).encode()
    files['members.sha256']=json.dumps({k:hashlib.sha256(v).hexdigest() for k,v in files.items()},sort_keys=True).encode()
    with tarfile.open(dest,'x:gz') as archive:
        for name,value in sorted(files.items()):
            entry=tarfile.TarInfo(name)
            entry.mode=0o444
            entry.size=len(value)
            archive.addfile(entry,io.BytesIO(value))


if __name__=='__main__':
    import sys
    build(Path(sys.argv[1]))
