"""One independent fair bit per workflow per pair of rounds, saved prospectively."""
import hashlib
import json
from pathlib import Path
import secrets
import sys

def schedule(freeze, bits):
    if len(bits)!=15 or set(bits)-{'0','1'}:
        raise ValueError('Require fifteen saved binary draws')
    slots={}
    workflows=['noaa','lammps','gr4j']
    for slot in json.loads(freeze)['slots']:
        n=slot['position']
        flow=slot['route']
        which=int(bits[((n-1)//2)*3+workflows.index(flow)]) ^ ((n-1)%2)
        slots[slot['id']]=dict(round=n,workflow=flow,cohort=['plain','variant'][which])
    assert len(slots)==30
    return dict(source_sha256=hashlib.sha256(freeze).hexdigest(),
                method='One fair bit per workflow and pair; first slot variant when bit is one',
                bit_order=workflows,bits=bits,slots=slots)

if __name__=='__main__':
    root=Path(__file__).resolve().parent
    p=root/'schedule.json'
    if sys.argv[1:] == ['--verify']:
        old=json.loads(p.read_bytes())
        assert old==schedule((root.parent/'freeze.json').read_bytes(),old['bits'])
    elif sys.argv[1:] == ['--draw']:
        with p.open('x') as out:
            json.dump(schedule((root.parent/'freeze.json').read_bytes(),format(secrets.randbits(15),'015b')),out,indent=2)
            out.write('\n')
    else:
        raise SystemExit('Specify --draw once or --verify')
