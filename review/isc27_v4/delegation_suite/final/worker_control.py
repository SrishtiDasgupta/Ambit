"""Qualification-only two- and three-payload barrier, checked against sealed worker evidence."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

from ledger import read_sealed

HOST = 'white-lion-node1'


def verify(tag, bundle, output):
    ledger = read_sealed(output/'suite-ledger.jsonl', (output/'suite-ledger.sha256').read_text().strip())
    plan = json.loads((bundle/'operator-plan.json').read_bytes())
    actors = {r['action']: json.loads(r['evidence']['body']) for r in ledger if r['source']=='actor'}
    scheduler = {r['action']: r['evidence'] for r in ledger if r['source']=='scheduler' and '.' not in r['action']}
    view = json.loads(gzip.decompress((output/'views/AMBIT.json.gz').read_bytes()))
    gate_path = bundle.parent/'isc-f23-prolog'/f'{tag}-gates-{HOST}.json'
    receipts = json.loads(gate_path.read_bytes())['receipts']
    qual = json.loads((bundle/(HOST+'-qualification.json')).read_bytes())
    archive = bundle/(HOST+'-evidence.tar.gz')
    if view['source_failures'] or not qual['restored_idle_hook']:
        raise ValueError('worker capture or restoration failed')
    results = []
    with tarfile.open(archive) as transport:
        for width in (2,3):
            members = [f'wave{width}-{index}' for index in range(width)]
            starts = [actors[name+'.ack'] for name in members]
            ends = [actors[name+'-end.ack'] for name in members]
            if (len({r['boot'] for r in starts+ends})!=1 or {r['host'] for r in starts+ends}!={HOST} or
                    max(r['at'] for r in starts)>=min(r['at'] for r in ends)):
                raise ValueError(f'{width}-way payload overlap unproven')
            for name,start,end in zip(members,starts,ends):
                job = start['job']
                call = plan['calls'][name]
                if (end['job']!=job or scheduler[job]['state']!='COMPLETED' or
                        view['job_calls'].get(job)!=[call]):
                    raise ValueError(f'{name} ownership or exit mismatch')
                [gate] = [r for r in receipts if r['job']==job]
                terminal = qual['observed'][job]['terminal']
                if (gate['gap'] or gate['status']!='ready' or
                        not gate['started_ns']<=gate['collectors_ready_ns']<=gate['finished_ns']<start['at']
                        or qual['observed'][job]['status']!='retained'
                        or terminal['errors'] or terminal['collector_failures'] or terminal['storage']['errors']
                        or not all((terminal['raw_sources_finalized'],terminal['setup_ready'],
                                    terminal['cgroup_retired_before_close'],terminal['capture_lifecycle_complete'],
                                    terminal['storage']['archive_publication_complete_for_closed_streams']))):
                    raise ValueError(f'{job} incomplete gate or archive')
                path = '/nfshome/ambit-projects/'+plan['label']+'/'+name+'.input'
                opens = [r for r in view['operations'] if path in r.get('paths',[]) and r.get('read') and r.get('success')]
                if not opens or any((r['capture_job'],r['call'],r['attributed_job'])!=(job,call,job) for r in opens):
                    raise ValueError(f'{job} payload input was missing or assigned to another job/call')
                for component in ('notices','capture','replay'):
                    directory=f'job-{job}/'+component+'/'
                    sums=transport.extractfile(directory+'SHA256SUMS').read().decode().splitlines()
                    if not sums:raise ValueError('empty manifest '+directory)
                    for line in sums:
                        digest,member=line.split(None,1)
                        data=transport.extractfile(directory+member.strip()).read()
                        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('digest mismatch '+member)
                notices=[json.loads(line) for line in transport.extractfile(f'job-{job}/notices/notices.jsonl')]
                if not notices or any(str(r['notice']['job_id'])!=job for r in notices):
                    raise ValueError(f'{job} missing or mixed worker callbacks')
                results.append(dict(width=width,job=job,call=call,gate=gate,gate_seconds=(gate['finished_ns']-gate['started_ns'])/1e9,
                                    payload_start=start,payload_end=end,input_opens=[r['id'] for r in opens],notices=len(notices)))
    if len({r['job'] for r in results})!=5 or set(qual['observed'])!=set(scheduler) or len(receipts)!=5:
        raise ValueError('unexpected job or gate inventory')
    return dict(passed=True,tag=tag,host=HOST,jobs=results,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                gate_sha256=hashlib.sha256(gate_path.read_bytes()).hexdigest())


if __name__=='__main__':
    tag,bundle,output=sys.argv[1:]
    result=verify(tag,Path(bundle),Path(output))
    (Path(output)/'concurrency.json').write_text(json.dumps(result,indent=2)+'\n')
