"""Extract worker open records and agent-visible responses from the sealed archives."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / 'src/ambit').is_dir())
sys.path.insert(0, str(ROOT))
from src.ambit.isc_scope_replay_source import read_transport
from src.ambit.study_history_noaa import file_records


def extract(flow):
    slot = HERE.parent / f'h-v4-{flow}-02'
    packet = json.loads((slot/'packet.json').read_bytes())
    folder = ROOT/'temp'/('isc-campaign-shell-' + packet['capture_tag'])
    reader = json.loads((slot/'reader.json').read_bytes())
    records = []
    summaries = {}
    for job in packet['jobs_submitted']:
        name = 'white-lion-node1-evidence.tar.gz'
        data = read_transport(folder/name, expected_host='white-lion-node1', expected_job=job,
                              directory='job-'+job, expected_transport_sha256=packet['archive_sha256'][name])
        counts = Counter()
        for ordinal, row in file_records(data.members):
            paths = [p.decode(errors='backslashreplace') for p in (row.input_path,row.resolved_path)]
            counts['all_opens'] += 1
            counts['failed_opens'] += row.result < 0
            counts['path_truncated'] += row.input_path_truncated or row.resolved_path_truncated
            names = ' '.join(paths).lower()
            if flow == 'noaa':
                selected = row.result < 0 or '.nc' in names
            else:
                selected = any(x in names for x in ('restart','checkpoint','trajectory.in'))
            if selected:
                records.append(dict(job=job, ordinal=ordinal, comm=row.comm.decode(),pid=row.tgid,
                    flags=row.flags,result=row.result,path=paths[0],resolved=paths[1],
                    mount_ns=row.mount_namespace_inode,mount=row.mount_id,major=row.device_major,
                    minor=row.device_minor,inode=row.inode))
        with tarfile.open(folder/name) as archive:
            status=json.load(archive.extractfile('qualification.json'))['observed'][job]
        terminal=status['terminal']
        summaries[job] = dict(counts,source=data.evidence('filesystem/filesystem.raw'),
            boot=terminal['boot_id'], capture_seconds=(terminal['capture_stopped_boottime_ns']-
            status['coverage']['capture_started_boottime_ns'])/1e9, measurement_complete=terminal['measurement_complete'],
            cgroup_retired_before_close=terminal['cgroup_retired_before_close'])
        if job=='16773':
            objects={(r['major'],r['minor'],r['inode']) for r in records if r['job']==job and 'restart' in r['path']}
            summaries[job]['checkpoint_object_opens']=[n for n,r in file_records(data.members)
                if r.object_enriched and (r.device_major,r.device_minor,r.inode) in objects]
            summaries[job]['solver_fork']=[e for line in data.members['process/events.jsonl'].splitlines()
                if (e:=json.loads(line)['payload']).get('event',{}).get('child_pid')==1995904]
            with tarfile.open(folder/name) as archive:
                summaries[job]['rank_zero']=[x['notice'] for line in archive.extractfile('job-16773/notices/notices.jsonl')
                    if (x:=json.loads(line))['notice'].get('global_task_id')==0]
    with (HERE/(flow+'-opens.csv')).open('w',newline='') as f:
        writer=csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    name = 'white-lion-login-evidence.tar.gz'
    assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==packet['archive_sha256'][name]
    with tarfile.open(folder/name) as archive:
        messages=json.load(archive.extractfile('harness/journal/hermes-outcome.json'))['messages']
    replies={m['tool_call_id']:m['content'] for m in messages if m['role']=='tool'}
    selected=[]
    for i,m in enumerate(messages):
        for c in m.get('tool_calls') or []:
            cmd=json.loads(c['function']['arguments']).get('command','')
            if cmd.startswith('sbatch ') or flow=='noaa' and i in (1,23,27,29,49) or flow=='lammps' and i==99:
                selected.append(dict(message=i,call=c['id'],command=cmd,reply=replies[c['id']]))
    detail=dict(jobs=summaries,agent_visible=selected,bindings=[dict(job=b['binding']['job'],host=b['binding']['native_host'],
        pid=b['binding']['native_pid'],calls=b['credited_calls'],verdict=b['binding']['verdict']) for b in reader['bindings']])
    if flow=='noaa':
        detail['proxy']={}
        for p in sorted((folder/'proxy').glob('*/access.log')):
            end=json.loads((p.parent/'end.json').read_bytes())
            assert hashlib.sha256(p.read_bytes()).hexdigest()==end['access_log']['sha256']
            detail['proxy'][p.parent.name]=dict(lines=len(p.read_bytes().splitlines()),sha256=end['access_log']['sha256'])
    (HERE/(flow+'-sources.json')).write_text(json.dumps(detail,indent=2)+'\n')

if __name__=='__main__':
    for workflow in ('lammps','noaa'):
        extract(workflow)
