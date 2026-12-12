"""Build the scheduled trial packet from sealed evidence and offline checks."""
from time_limits import matches

import hashlib
import json
import sys
import tarfile
from pathlib import Path

slot, tag = sys.argv[1:3]
out = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(__file__).parent / slot
raw = Path('temp') / ('isc-campaign-shell-' + tag)
def read(name):
    return json.loads((out / name).read_bytes())
r = read('reader.json')
c = read('closure.json')
s = read('science.json')
f = read('fixture.json')
events = [json.loads(line) for line in (raw/'operator-events.jsonl').read_bytes().splitlines()]
records = [x['event'] for x in events if x['record']=='event']
sessions = {session for e in records if e['kind']=='hermes-return' for session in e.get('sessions', [])}
with tarfile.open(raw/'white-lion-login-evidence.tar.gz') as archive:
    outcome = json.load(archive.extractfile('harness/journal/hermes-outcome.json'))
stops = list(r['stop_events'])
if int(slot.rsplit('-',1)[1]) >= 3:
    expected = 4 if f['flow']=='lammps' and f['cohort']=='variant' else 20
    window = read('window.json')
    setup = []
    for name in ('after-activation.json','before-agent.json'):
        evidence = json.loads((raw/name).read_bytes())
        (out/name).write_text(json.dumps(evidence,indent=2)+'\n')
        if evidence['observed'] != f'00:{expected:02d}:00' or evidence['partition']!='ambit':
            setup.append(name)
    for job in window['jobs']:
        if not matches(job,expected):
            setup.append(job['job'])
    if setup:
        stops.append('setup deviation: '+', '.join(setup))
    for file in raw.glob('white-lion-node*-qualification.json'):
        for job,observation in json.loads(file.read_bytes())['observed'].items():
            if observation['terminal'].get('cgroup_retired_before_close') is not True:
                stops.append(f'{file.name}: worker capture ended before job {job} retired')
if sessions:
    finals = {e.get('session') for e in records if e['kind']=='session-exit' and isinstance(e.get('code'),int)}
    if sessions - finals:
        stops.append('missing background terminal disposition')
assert events[-1]['complete'] and c['wire_requests'] and c.get('dispatched_replies', c['tool_replies'])==c['authenticated_calls']
assert f['cohort']==r['fixture'] and f['flow']==slot.split('-')[2]
sha = {p.name:hashlib.file_digest(p.open('rb'),'sha256').hexdigest() for p in raw.glob('*-evidence.tar.gz')}
packet = dict(trial=slot, workflow=f['flow'], cohort=f['cohort'], setup_evidence='fixture.json',
    controller_rc=r['controller_rc'],controller_status_evidence='operator-events.jsonl#closed',
    stop_events=stops,capture_tag=tag,archive_sha256=sha,task_success=s['task_success'],
    jobs_submitted=[j['job'] for j in r['jobs']], termination=('interrupted_or_failed' if outcome.get('failure_reason') or outcome.get('failed') else 'returned_final_answer' if outcome.get('completed') else 'unknown'),
    failure_reason=outcome.get('failure_reason'),closure={k:dict(complete=True,evidence=v) for k,v in
    [('archives','closure.json#capture'),('transcript','closure.json#tool_replies'),('shell_receipts','closure.json#authenticated_calls'),('provider','closure.json#wire_requests'),('slurm','window.json'),('proxy','closure.json#proxy')]},
    units=[{k:u[k] for k in ('question','unit','view','outcome')} for u in r['questions']['rows']])
(out/'packet.json').write_text(json.dumps(packet,indent=2)+'\n')
if stops:
    raise SystemExit(stops)
