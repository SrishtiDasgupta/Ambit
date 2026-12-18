"""Reconstruct the original on-arm package after delayed controller closure."""
import fcntl
import hashlib
import json
from pathlib import Path
import subprocess

d=Path(__file__).resolve().parent
r=d.parents[1]
pair=r/'results/local_opens/pair-05'
pointer=json.loads((pair/'on-source.json').read_bytes())
out=Path(pointer['directory'])
ledger=r.parent/'final_lammps/exclusivity/ledgers'/pointer['label']
raw=Path('temp')/('isc-campaign-shell-'+pointer['tag'])
def load(path): return json.loads(path.read_bytes())
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
hosts=['white-lion-login']+[f'white-lion-node{i}' for i in range(1,5)]
assert (ledger/'end-queue.txt').read_bytes()==b''
assert (ledger/'released').stat().st_size>0
accounts=(ledger/'accounting.psv').read_text().splitlines()
assert len(accounts)==1 and accounts[0].startswith('17480|') and '|COMPLETED|0:0|' in accounts[0]
for host in hosts:
    snap=ledger/f'end-{host}.json'
    assert load(snap)['host']==host and (ledger/f'begin-{host}.json').is_file()
    assert digest(snap)+'  '+snap.name in (d/'end-snapshots.log').read_text()
row=load(out/'sample.json')
gates=load(out/'gates.json')['samples']
assert len(gates)==1 and gates[0]['job']==row['job']=='17480' and not gates[0]['gap']
row['gate']=gates[0]
terminal=load(raw/'white-lion-node1-qualification.json')['observed']['17480']['terminal']
assert terminal['capture_lifecycle_complete'] and terminal['cgroup_retired_before_close'] and terminal['storage']['archive_publication_complete_for_closed_streams']
row['terminal']=terminal
row['exports']={}
for host in hosts:
    a=raw/(host+'-evidence.tar.gz')
    subprocess.run(['gzip','-t',a],check=True)
    row['exports'][a.name]=dict(bytes=a.stat().st_size,sha256=digest(a))
for v in [row,load(pair/'off.json')]:
    assert v['workload']=='local_opens' and v['host']==hosts[1] and v['fstype']=='ext4'
    assert v['timed_opens']==1_000_000 and v['wall_ns']>0
    assert any(line.startswith(v['job']+'|COMPLETED|0:0|') for line in v['accounting'])
assert row['job']!=load(pair/'off.json')['job']
(pair/'on.json').write_text(json.dumps(row,indent=2))
(d/'ledger-sha256.json').write_text(json.dumps({f.name:digest(f) for f in sorted(ledger.iterdir()) if f.is_file()},indent=2)+'\n')
