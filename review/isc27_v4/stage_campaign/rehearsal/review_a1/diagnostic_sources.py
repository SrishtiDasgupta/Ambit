"""Descriptive stream checks, kept separate from frozen scoring on an incomplete capture."""
import json,tarfile,collections,hashlib
from pathlib import Path
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout
from src.ambit.isc_e1_native import submission_witnesses
here=Path(__file__).parent
base=here/'evidence/a1noaa'
with tarfile.open(base/'white-lion-login-evidence.tar.gz') as t:
    records=decode_successful_exec_with_stdout(t.extractfile('replay/success/events.jsonl').read())
    execs=[e for e in records if hasattr(e,'filename')]
    tools=[dict(ordinal=e.sequence,file=e.filename.decode()) for e in execs if e.filename.split(b'/')[-1] in (b'sbatch',b'salloc',b'sattach',b'srun')]
    terms=json.load(t.extractfile('replay/capture-storage-report.json'))['archive_terminal_receipts']
    d=json.load(t.extractfile('harness/evidence/journal/hermes-outcome.json'))
    group=json.load(t.extractfile('harness/evidence/shell-receipts.json'))
    actual=[c for m in d['messages'] for c in m.get('tool_calls') or []]
    unmatched=[dict(id=c['id'],tool=c['function']['name']) for c in actual if c['id'] not in {g.get('tool_call_id') for g in group}]
    stderr=t.extractfile('replay/network-connect/collector.stderr').read().decode(errors='replace')
    counter=collections.Counter()
    for txt in stderr.replace('\\n','\n').splitlines():
        if 'rejected record' in txt:counter[txt.split('rejected record ',1)[1]]+=1
    summary=dict(native_execs=len(execs),launchers=tools,stdout_job_bindings=[str(j) for j,_ in submission_witnesses(records)],unmatched_proposals=unmatched,rc1_collector_diagnostic=counter,stream_receipts=terms)
def disks(name):
    stats={}
    for line in (here/'evidence'/name/'storage.log').read_text().splitlines():
        if '"msg": "{' in line:
            obj=json.loads(json.loads(line.strip().partition(': ')[2].rstrip(',')))
            stats[obj['host']]=obj['observer']['available_bytes']
    return stats
before=disks(base.name)
after=disks('a1lammps')
summary['host_free_bytes']={k:dict(before=v,next_preflight=after[k],net_change=after[k]-v) for k,v in before.items()}
(here/'noaa-diagnostic-sources.json').write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
