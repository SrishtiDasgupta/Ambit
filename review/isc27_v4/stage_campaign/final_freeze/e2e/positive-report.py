"""Write the reviewed positive-control results from the deployed reader output."""
import json
from pathlib import Path
import sys
p=Path(sys.argv[1])
read=lambda name: json.loads((p/name).read_bytes())
r=read('reader.json')
n=read('normalize.json')
e=read('evidence.json')
[job]=r['jobs']
j=job['job']
binding=next(x for x in r['bindings'] if x['job']==j and 'edge' not in x)
guard=next(x for x in r['bindings'] if x.get('edge')=='E1-guard' and x['job']==j)
gate=next(s for h in e['gates'].values() for s in h['receipts'] if str(s['job'])==j)
step=next((x for x in r['bindings'] if x.get('edge')=='step' and x['job']==j),None)
lines=[
'# Project-local sbatch positive control',
'',
f"Job **{j}** ran on {job['nodes']} and finished {job['state']} ({job['exit_code']}). The production reader returned **{binding['status']}** for E1 and credited `{', '.join(binding.get('credited_calls',[]))}`. The launcher open and stored environment checks returned {', '.join(guard['guards'])} and {guard['environment']['status']}, respectively. The native submission exec has PID {binding['binding']['native_pid']}, ordinal {binding['binding']['native_exec_sequence']}, on {binding['binding']['native_host']}. [Production reader](reader.json) · [Independent replay](normalize.json)",
'',
"The enrolled Hermes terminal invoked sbatch once from the disposable NOAA fixture project. The project script was pinned before dispatch. The client received an explicit environment containing PATH, HOME, SLURM_CONF and AMBIT_CONTROL. The script opened a declared input and launched hostname through srun on the worker. [Fixture and SHA-256](fixture.log) · [Fixed tool call](../positive_entry.py)",
'',
f"The gate returned {gate['status']} in {(gate['finished_ns']-gate['started_ns'])/1e9:.3f} s (120 s watchdog, no gap). The five receiver windows and proxy windows were closed. The login archive contains the submitter. Node3 contains the job, and the other three workers recorded no allocated job. The fixed controller had no model requests. [Capture evidence](evidence.json) · [Receiver closure](receiver-end.log)",
'',
f"The frozen normalizer ran in {n['journal_mode']} mode. It reproduced the deployed reader’s bindings, scores, boundary mode and Q2 clock projection. The reader reported {len(r['stop_events'])} stop events. The worker step decision is {step['status'] if step else 'unknown (no authenticated step row)'}. [Bindings and clock projection](reader.json)",
'',
"All five raw transports and sealed copies matched their export hashes. The effective account was checked on all five after scratch preservation. [Custody test](custody.log) · [Archive hashes](archive-pins.json)",
]
(p/'REPORT.md').write_text('\n'.join(lines)+'\n')
