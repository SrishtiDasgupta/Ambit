"""Verify activated limits, five terminal archives, and post-timeout file opens."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile
here=Path(__file__).resolve().parent
repo=here.parents[4]
sys.path.insert(0,str(repo))
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.study_history_noaa import file_records

def audit(tag,minutes,target):
    folder=repo/'temp'/('isc-campaign-shell-'+tag)
    checks={k:json.loads((folder/(k+'.json')).read_bytes()) for k in ('after-activation','before-agent')}
    assert all(c['observed']==f'00:{minutes:02d}:00' and c['partition']=='ambit' for c in checks.values())
    results={}
    for path in sorted(folder.glob('*-evidence.tar.gz')):
        host=path.name.removesuffix('-evidence.tar.gz')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        with tarfile.open(path) as tar:
            report=json.load(tar.extractfile('qualification.json'))
        results[host]=dict(archive=digest)
        if host=='white-lion-login':
            assert report['controller_rc']==0
            terminals=[report['terminal']]
        else:
            terminals=[]
            for job,record in report['observed'].items():
                t=record['terminal']
                terminals.append(t)
                assert t['cgroup_retired_before_close']
                replay=read_transport(path,expected_host=host,expected_job=job,directory='job-'+job,expected_transport_sha256=digest)
                matches=[(n,r) for n,r in file_records(replay.members) if r.result>=0 and target.encode() in (r.input_path,r.resolved_path.split(b'/')[-1])]
                assert matches
                start=record['coverage']['capture_started_boottime_ns']
                result=[dict(ordinal=n,pid=r.tgid,inode=r.inode,seconds_after_start=(r.entry_boot_ns-start)/1e9) for n,r in matches]
                if minutes==20: assert max(m['seconds_after_start'] for m in result)>240
                results[host].update(job=job,opens=result,retired=True,capture_seconds=(t['capture_stopped_boottime_ns']-start)/1e9)
        for t in terminals:
            assert t['capture_lifecycle_complete'] and all(rc==0 for rc in t['collector_exit_codes'].values())
            st=t['storage']
            assert st['archive_publication_complete_for_closed_streams'] and not st['errors']
            assert all(s['status']=='eof' for s in st['streams'].values())
    assert len(results)==5 and any('opens' in r for r in results.values())
    (here/(tag+'.json')).write_text(json.dumps(dict(checks=checks,hosts=results),indent=2)+'\n')

if __name__=='__main__':
    audit(sys.argv[1],int(sys.argv[2]),sys.argv[3])
