"""Reconcile the login capture, authenticated calls and independent Slurm SubmitLines."""
import base64
import hashlib
import json
from pathlib import Path
import tarfile

from src.ambit.isc_e1_native import submission_witnesses
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

out = Path(__file__).resolve().parent
repo = next(p for p in out.parents if (p/'.git').is_dir())
packet = json.loads((out.parent/'h-v4-lammps-04/packet.json').read_bytes())
root = repo/'temp'/('isc-campaign-shell-'+packet['capture_tag'])
def sha(data): return hashlib.sha256(data).hexdigest()
archive = root/'white-lion-login-evidence.tar.gz'
assert sha(archive.read_bytes())==packet['archive_sha256'][archive.name]
with tarfile.open(archive) as t:
    binding=json.load(t.extractfile('replay/capture-binding.json'))
    terminal=json.load(t.extractfile('replay/capture-terminal.json'))
    process = t.extractfile('replay/process/events.jsonl').read()
    success = t.extractfile('replay/success/events.jsonl').read()
    assert success==(root/'controller-success.jsonl').read_bytes()
decode=lambda obj:base64.b64decode(obj['data']).decode()
stream=[json.loads(line)['payload'] for line in process.splitlines() if json.loads(line)['record_kind']=='event']
sx = decode_successful_exec_with_stdout(success)
proofs = {j:w[1].sequence for j,w in submission_witnesses(sx)}
native=[r for r in sx if hasattr(r,'filename')]
journal=(root/'operator-events.jsonl').read_bytes()
op=[json.loads(l) for l in journal.splitlines()]
assert op[-1]['record']=='closed' and op[-1]['complete']
report=dict(host=op[0]['host'],boot=op[0]['boot'],archive_sha256=sha(archive.read_bytes()),
            process_sha256=sha(process),success_sha256=sha(success),operator_journal_sha256=sha(journal),
            enrollment=op[0],capture_cgroup=binding['capture_cgroup'],collector_exit_codes=terminal['collector_exit_codes'],
            capture_lifecycle_complete=terminal['capture_lifecycle_complete'],qualified_sbatch_prints=proofs,jobs={})
for job,call in [('16796','chatcmpl-tool-a695b9e416bff946'),('16798','chatcmpl-tool-b4a15c7b8bdb55d9')]:
    events=[x['event'] for x in op if x.get('event',{}).get('call')==call]
    executor,=[x for x in events if x['kind']=='executor']
    returned,=[x for x in events if x['kind']=='hermes-return']
    pid=executor['pid']
    exe,=[x for x in native if x.tgid==pid and x.filename==b'/usr/bin/srun']
    argv=[b.decode() for b in exe.observed_argv]
    chain=[]
    at=exe.boot_ns
    while True:
        births=[r for r in stream if r['event_kind']=='fork' and r['event']['child_pid']==pid and r['common']['boot_ns']<=at]
        birth=max(births,key=lambda r:r['common']['boot_ns'],default=None)
        since=birth['common']['boot_ns'] if birth else 0
        assert not any(r['event_kind']=='exit' and r['event']['pid']==pid and since<=r['common']['boot_ns']<at for r in stream)
        # Process and success probes report exec separately; allow for probe order.
        images=[dict(seq=r['common']['sequence'],image=decode(r['event']['filename'])) for r in stream
                if r['event_kind']=='exec' and r['event']['pid']==pid and since<=r['common']['boot_ns']<=at]
        entry=dict(tid=pid,images=images)
        chain.append(entry)
        if not birth:break
        c=birth['common'];entry.update(birth_seq=c['sequence'],birth_ns=c['boot_ns'],parent_tid=c['pid'],parent_tgid=c['tgid'],parent_comm=decode(c['comm']))
        pid=c['pid'];at=c['boot_ns']
    assert pid==op[0]['pid'] and job not in proofs
    assert executor['begin']<=chain[0]['birth_ns']<=executor['boot_ns']
    assert sum(x.filename==exe.filename and x.observed_argv==exe.observed_argv for x in native)==1
    log=(out/'accounting.log').read_text()
    assert any(job+' -nP ' in l and ' '.join(argv) in l for l in log.splitlines())
    assert returned['boot_ns']<exe.boot_ns<events[-1]['boot_ns']
    report['jobs'][job]=dict(call=call,operator=events,launch_chain=chain,success_seq=exe.sequence,argv=argv,
        cgroup_id=exe.cgroup_id,session_id=exe.session_id,realtime_min_ns=exe.realtime_min_ns,realtime_max_ns=exe.realtime_max_ns,exec_ns=exe.boot_ns,exec_after_return_ms=(exe.boot_ns-returned['boot_ns'])/1e6)
(out/'login.json').write_text(json.dumps(report,indent=2)+'\n')

slot=out.parent/'h-v4-lammps-04'
reader=json.loads((slot/'reader.json').read_bytes())
node=root/'white-lion-node1-evidence.tar.gz'
assert sha(node.read_bytes())==packet['archive_sha256'][node.name]
with tarfile.open(node) as t:
    members=t.getnames()
    verdicts=json.load(t.extractfile('qualification.json'))
assert members==['qualification.json'] and set(verdicts['flagged'])==set(report['jobs'])
closure=dict(worker_archive_sha256=sha(node.read_bytes()),members=members,worker=verdicts,
             bindings=[r for r in reader['bindings'] if r['job'] in report['jobs']],
             stop_events=packet['stop_events'],closure=packet['closure'],science_pass=packet['task_success'],
             source_sha256={f:sha((slot/f).read_bytes()) for f in ('reader.json','packet.json','science.json','closure.json')})
(out/'closure-evidence.json').write_text(json.dumps(closure,indent=2)+'\n')
