"""Reconcile a disposable fixed control, preserving individual failed gates."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tarfile

here = Path(__file__).resolve().parent
repo = here.parents[4]
tag = sys.argv[1]
source = repo/'temp'/('isc-campaign-shell-'+tag)
out = here/tag
def read(p):
    return json.loads(p.read_bytes())
def sha(b):
    return hashlib.sha256(b).hexdigest()

result = dict(tag=tag, hosts={}, calls={}, receiver={}, gates={})
for host in ('white-lion-login', *(f'white-lion-node{i}' for i in range(1,5))):
    path = source/(host+'-evidence.tar.gz')
    if not path.exists():
        result['hosts'][host] = dict(error='missing export')
        continue
    with tarfile.open(path) as a:
        def data(name):
            return a.extractfile(name).read()
        def obj(name):
            return json.loads(data(name))
        files = set(a.getnames())
        scope = {}
        h = result['hosts'][host] = dict(sha256=sha(path.read_bytes()), scopes=scope)
        if 'qualification.json' not in files:
            h['error']='missing host qualification'
            continue
        qual = obj('qualification.json')
        if host=='white-lion-login':
            h['controller_rc']=qual['controller_rc']
            targets = {'login':qual['terminal']}
            for call in ('direct','allocator','login-network','batch','worker-result','project-submit'):
                name='harness/journal/'+call+'-transcript.json'
                if name in files:
                    response=json.loads(obj(name)['returned'])
                    result['calls'][call]={k:response.get(k) for k in ('exit_code','output','status')}
        else:
            h['restored_idle_hook']=qual['restored_idle_hook']
            targets = {job:v['terminal'] for job,v in qual['observed'].items()}
            gate=repo/'temp/isc-f23-prolog'/(tag+'-gates-'+host+'.json')
            if gate.is_file():
                g=read(gate)
                result['gates'][host]=dict(configuration=g['configuration'], receipts=g['receipts'])
        for job,t in targets.items():
            st=t['storage']
            receipts=st['archive_terminal_receipts']
            closed=bool(receipts and st['archive_publication_complete_for_closed_streams']
                        and set(receipts)==set(st['streams']) and all(s['status']=='eof' and
                        s['storage_terminal_sha256']==receipts[k]['terminal_sha256'] for k,s in st['streams'].items()))
            scope[job]=dict(closed=closed, stream_count=len(receipts), collector_exits=t['collector_exit_codes'],
                            lifecycle=t['capture_lifecycle_complete'], complete=t['measurement_complete'],
                            storage_errors=st['errors'], backlog=st['backlog']['unacknowledged_bytes'])
            prefix='' if job=='login' else f'job-{job}/'
            buf=data(prefix+'replay/network-connect/events.raw')
            pos=ordinal=0
            dns=[]
            while pos<len(buf):
                _,_,width=struct.unpack_from('<HHI',buf,pos)
                if width not in (352,400) or pos+width>len(buf): raise ValueError(f'Bad network frame {host}/{job}/{ordinal}')
                ordinal+=1
                if struct.unpack_from('<HH',buf,pos+88)==(3,17) and struct.unpack_from('<H',buf,pos+104)[0]==53:
                    dns.append(dict(record=ordinal,pid=struct.unpack_from('<I',buf,pos+52)[0]))
                pos+=width
            scope[job]['dns_connects']=dns
    folder=source/'proxy'/host
    end=read(folder/'end.json')
    payload=(folder/'access.log').read_bytes()
    h['proxy']=dict(matches_pin=sha(payload)==end['access_log']['sha256'],stable=end['policy_stable'],
                    issues=end['issues'],noaa=[l for l in payload.decode().splitlines() if 'ncei.noaa.gov' in l])
if (source/'operator-events.jsonl').is_file():
    journal=[json.loads(l) for l in (source/'operator-events.jsonl').read_bytes().splitlines()]
    result['operator']=dict(closed=journal[-1], events=[(r['event']['kind'], r['event'].get('call')) for r in journal if r.get('record')=='event'])
print(json.dumps(result,indent=2,sort_keys=True))
