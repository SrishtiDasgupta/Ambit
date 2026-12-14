"""Write a separate test ledger, checking delivered sidecars against the sealed manifests."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile

here=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(data):return hashlib.sha256(data).hexdigest()
def sidecars(archive):
    members={}
    with tarfile.open(archive, 'r|gz') as f:
        for entry in f:
            if not entry.isfile() or '/replay/' not in '/'+entry.name:continue
            folder,member=('/'+entry.name).split('/replay/',1)
            folder=folder.strip('/') or 'login'
            if member in ('capture-profile.json','capture-terminal.json','SHA256SUMS','filesystem/nfs-domain.json','filesystem/nfs-handles.bin'):
                payload=f.extractfile(entry).read()
                members.setdefault(folder,{})[member]=payload
    scopes=[]
    for name,data in members.items():
        pins=dict(line.split('  ',1)[::-1] for line in data['SHA256SUMS'].decode().splitlines())
        for file in data:
            if file!='SHA256SUMS' and sha(data[file])!=pins[file]:raise ValueError((archive,name,file))
        cfg=json.loads(data['capture-profile.json'])
        scopes.append(dict(directory=name,scope=cfg['observed_cgroup'],profile=sha(data['capture-profile.json']),
            sealed_manifest=sha(data['SHA256SUMS']),closed=json.loads(data['capture-terminal.json'])['capture_lifecycle_complete'],
            selected='nfs-open-handles-v1' in cfg,sidecar_sha256=pins.get('filesystem/nfs-handles.bin') if 'filesystem/nfs-handles.bin' in data else None,
            domain_sha256=pins.get('filesystem/nfs-domain.json') if 'filesystem/nfs-domain.json' in data else None))
    return scopes

def record(work,slot):
    dst=here/'results'/slot
    packet=read(dst/'packet.json')
    tag=packet['capture_tag']
    raw=work/'temp'/('isc-campaign-shell-'+tag)
    capture={}
    for file,pin in packet['archive_sha256'].items():
        p=raw/file
        assert sha(p.read_bytes())==pin
        capture[file]=dict(archive=pin,scopes=sidecars(p))
    results=read(dst/'result-provenance.json')
    for f,h in results['outputs'].items():assert sha((dst/f).read_bytes())==h
    row=dict(slot=slot,classification='test',eligible_for_counts=False,reader=read(here.parent/'reader-package.json'),
        launch=read(raw/'launch.json'),source=results['input_manifest'],report=sha((dst/'result-provenance.json').read_bytes()),
        release=sha((here/'smoke-release.json').read_bytes()),captures=capture,closure=packet['closure'],outputs=results['outputs'])
    (dst/'test-ledger.json').write_text(json.dumps(row,indent=2,sort_keys=True)+'\n')
    ledger=[read(f) for f in sorted((here/'results').glob('*/test-ledger.json'))]
    (here/'test-ledger.json').write_text(json.dumps(ledger,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':record(Path(sys.argv[1]),sys.argv[2])
