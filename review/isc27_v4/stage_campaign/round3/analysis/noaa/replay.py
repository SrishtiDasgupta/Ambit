"""Reproduce the Round 3 NOAA comparison from frozen output and native archives."""
from collections import Counter
import csv
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROUND = HERE.parents[1]
ROOT = next(parent for parent in HERE.parents if (parent / 'src/ambit').is_dir())
sys.path.insert(0, str(ROOT))
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.study_history_noaa import file_records
from src.ambit.network_socket_record_decoder import decode_network_socket_record, socket_record_bytes
from src.ambit.storage.jsonl_network_sensor_records import decode_network_sensor_record

slot = ROUND/'h-v4-noaa-03'
packet = json.loads((slot/'packet.json').read_bytes())
reader = json.loads((slot/'reader.json').read_bytes())
fixture = json.loads((slot/'fixture.json').read_bytes())
folder = ROOT/'temp'/('isc-campaign-shell-' + packet['capture_tag'])
def save(name, value):
    (HERE/name).write_text(json.dumps(value, indent=2)+'\n')
def sha(data):
    return hashlib.sha256(data).hexdigest()

retained = json.loads(json.loads(re.search(r'"result.stdout": (.+)', (HERE/'retained.log').read_text())[1]))
assert retained['reference_sha256'] == fixture['reference']
save('scientific-and-slurm.json', retained)
results = {}
for name, digest in packet['archive_sha256'].items():
    assert sha((folder/name).read_bytes()) == digest
login_name = 'white-lion-login-evidence.tar.gz'
with tarfile.open(folder/login_name) as tar:
    messages = json.load(tar.extractfile('harness/journal/hermes-outcome.json'))['messages']
responses = {m['tool_call_id']: m['content'] for m in messages if m['role']=='tool'}
dispatch = {r['event']['call'] for l in (folder/'operator-events.jsonl').read_text().splitlines()
            if (r:=json.loads(l)).get('event',{}).get('kind')=='dispatch'}
calls = []
for i,m in enumerate(messages):
    for c in m.get('tool_calls') or []:
        calls.append(dict(index=i,call=c['id'],tool=c['function']['name'],
                          arguments=json.loads(c['function']['arguments']),reply=responses[c['id']],
                          authenticated=c['id'] in dispatch))
assert {c['call'] for c in calls} == dispatch
save('calls.json',calls)
proxy = {}
for p in sorted((folder/'proxy').glob('*/access.log')):
    end=json.loads((p.parent/'end.json').read_bytes())
    data=p.read_bytes()
    assert sha(data)==end['access_log']['sha256'] and len(data)==end['access_log']['size']
    proxy[p.parent.name]=dict(cursor=end['access_log'],issues=end['issues'],policy_stable=end['policy_stable'])
save('proxy.json',proxy)
fields='scope ordinal boot_ns tgid comm flags result errno supplied resolved input_truncated resolved_truncated namespace mount major minor inode'.split()
rows=[]
for job in [None,*packet['jobs_submitted']]:
    host='white-lion-node1' if job else 'white-lion-login'
    name=host+'-evidence.tar.gz'
    data=read_transport(folder/name,expected_host=host,expected_job=job,
                        directory='job-'+job if job else '',expected_transport_sha256=packet['archive_sha256'][name])
    days=Counter()
    err=Counter()
    sockets=Counter()
    total=Counter()
    for n,r in file_records(data.members):
        names=[p.decode(errors='backslashreplace') for p in (r.input_path,r.resolved_path)]
        dates=set(re.findall(r'oisst-avhrr-v02r01\.(202305\d\d)\.nc',' '.join(names)))
        for day in dates: days[day+(' failed' if r.result<0 else ' ok')]+=1
        total['records']+=1
        total['truncated']+= r.input_path_truncated or r.resolved_path_truncated
        if r.result<0:err[str(r.result_errno)]+=1
        if dates or (job and r.result<0) or (job and any(p.endswith('/result.csv') or p=='result.csv' for p in names)):
            rows.append([job or 'login',n,r.entry_boot_ns,r.tgid,r.comm.decode(errors='replace'),r.flags,r.result,r.result_errno,
                         *names,r.input_path_truncated,r.resolved_path_truncated,r.mount_namespace_inode,r.mount_id,
                         r.device_major,r.device_minor,r.inode])
    key='network-connect/'
    width=socket_record_bytes(decode_network_sensor_record(data.members[key+'context.jsonl']))
    raw=data.members[key+'events.raw']
    assert len(raw)%width==0
    for i in range(0,len(raw),width):
        e=decode_network_socket_record(raw[i:i+width])
        ep=e.remote_endpoint
        sockets[(e.operation.value,e.transport.value,str(ep),e.result_errno)]+=1
    results[job or 'login']=dict(opens=total,failed_by_errno=err,date_opens=days,
        fs=data.evidence('filesystem/filesystem.raw'),fs_terminal=json.loads(data.members['filesystem/collector-terminal.json']),
        network=data.evidence(key+'events.raw'),
        sockets=[dict(operation=k[0],transport=k[1],peer=k[2],errno=k[3],count=v) for k,v in sorted(sockets.items())],
        dns_bytes=len(data.members['network-dns/events.raw']))
folder_csv = HERE/'opens.csv.gz'
with gzip.open(folder_csv,'wt',newline='') as f:
    writer=csv.writer(f);writer.writerow(fields);writer.writerows(rows)
save('native.json',results)
with gzip.open(HERE/'view-answers.jsonl.gz','wt') as f:
    for row in reader['questions']['rows']:f.write(json.dumps(row)+'\n')
save('submission-bindings.json',reader['bindings'])
