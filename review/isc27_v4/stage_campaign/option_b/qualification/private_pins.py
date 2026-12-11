"""Known study-private file identities on the operator workstation."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

here=Path(__file__).resolve().parent
repo=here.parents[4]
def main():
    pins={}
    def add(name,data):
        pins.setdefault(len(data),{})[sha256(data).hexdigest()]=name
    for p in (here.parent/'score.py', here.parent/'entry.py', here.parent/'stage.py',here.parent/'provision.py',
              *sorted((repo/'src/ambit').glob('isc_campaign*.py')),
              *sorted((repo/'src/ambit').glob('isc_scope*.py')),
              repo/'src/ambit/lammps_task_oracle.py',
              *sorted((repo/'deploy/ansible/files/ambit_campaign_receipt').glob('*.py'))):
        add(p.name,p.read_bytes())
    for name in ('noaa','gr4j','lammps'):
        add(name+' scoring reference',(repo/'temp/option-b-private'/f'{name}.json').read_bytes())
    fixture=repo/'temp/isc-campaign-shell-f23q02/scientific-fixture.tar.gz'
    add('historical scientific fixture',fixture.read_bytes())
    with tarfile.open(fixture) as arc:
        for m in arc.getmembers():
            if m.isfile() and ('/contract/' in m.name or m.name.endswith('.sbatch')):
                add(m.name,arc.extractfile(m).read())
    json.dump(pins,sys.stdout,sort_keys=True)

if __name__=='__main__': main()
