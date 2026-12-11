"""Read terminal digests, UDP frames, shell results and Squid byte windows."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tarfile

def sha(data):
    return hashlib.sha256(data).hexdigest()

def analyze(path):
    report={'source':path.name,'hosts':{},'shell':{},'background':[]}
    for archive in sorted(path.glob('*-evidence.tar.gz')):
        host=archive.name.split('-evidence.')[0]
        with tarfile.open(archive) as t:
            def data(name):
                return t.extractfile(name).read()
            qual=json.loads(data('qualification.json'))
            targets={'login':qual['terminal']} if 'terminal' in qual else {j:v['terminal'] for j,v in qual['observed'].items()}
            streams={}
            for job,terminal in targets.items():
                store=terminal['storage']
                prefix='' if job=='login' else 'job-'+job+'/'
                receipts=store['archive_terminal_receipts']
                source=prefix+'replay/network-connect/'
                native=json.loads(data(source+'terminal.json'))
                buf=data(source+'events.raw')
                offset=n=0
                controls=[]
                while offset<len(buf):
                    version,kind,width=struct.unpack_from('<HHI',buf,offset)
                    if width not in (352,400) or offset+width>len(buf): raise ValueError('partial native frame')
                    n+=1
                    op,transport=struct.unpack_from('<HH',buf,offset+88)
                    port,=struct.unpack_from('<H',buf,offset+104)
                    comm=buf[offset+328:offset+344].rstrip(b'\0').decode(errors='replace')
                    if comm.startswith('python') and (op,transport)==(3,17) and port in (0,53535,53):
                        controls.append(dict(record=n,port=port,transport=transport,comm=comm,
                                             tgid=struct.unpack_from('<I',buf,offset+52)[0]))
                    offset+=width
                assert n==native['events_written']
                streams[job]=dict(
                    capture_complete=terminal['capture_lifecycle_complete'],overall_measurement_complete=terminal['measurement_complete'],
                    source_verification=terminal['source_semantic_verification'],collector_exits=terminal['collector_exit_codes'],
                    storage_errors=store['errors'],unacknowledged_bytes=store['backlog']['unacknowledged_bytes'],
                    closed=(set(receipts)==set(store['streams']) and all(
                        s['status']=='eof' and s['storage_terminal_sha256']==receipts[key]['terminal_sha256']
                        for key,s in store['streams'].items()) and store['archive_publication_complete_for_closed_streams']),
                    terminal_receipts=receipts,network_terminal=native,matching_frames=controls)
            if 'terminal' in qual:
                report['active_collector_sha256']=qual['release']['artifacts']['network_connect_shutdown_collector']
                for label in ('login-network','worker-network','worker-result','background-exit'):
                    meta=json.loads(data('harness/journal/'+label+'-transcript.json'))
                    report['shell'][label]=json.loads(meta['returned'])
                for group in json.loads(data('harness/shell-receipts.json')):
                    for row in group['records']:
                        if row['event'].startswith('session-exit'):
                            report['background'].append(row)
            proxy=path/'proxy'/host
            end=json.loads((proxy/'end.json').read_bytes())
            payload=(proxy/'access.log').read_bytes()
            assert sha(payload)==end['access_log']['sha256']
            report['hosts'][host]=dict(archive=archive.name,sha256=sha(archive.read_bytes()),
                captured=streams,proxy=dict(window=end['access_log'],issues=end['issues'],
                stable=end['policy_stable'],rows=payload.decode().splitlines()))
    if len(report['hosts'])!=5:
        raise ValueError('incomplete export')
    return report

if __name__=='__main__':
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
