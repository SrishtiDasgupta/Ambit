"""One recorded test submission. Print only the known script and selected environment marker."""
import json
from pathlib import Path
import subprocess
import time
import uuid

def command(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs).strip()

if command('squeue','-h','-p','ambit'):
    raise RuntimeError('ambit occupied')
marker = uuid.uuid4().hex
script = '#!/bin/sh\nset -eu\ntest "$AMBIT_ACCOUNTING_CONTROL" = '+marker+'\n'
job = command('runuser','-u','user_srishti','--','env','-i','HOME=/nfshome/user_srishti',
              'PATH=/usr/bin:/bin','AMBIT_ACCOUNTING_CONTROL='+marker,'/usr/bin/sbatch',
              '--wait','--parsable','--export=ALL','--chdir=/tmp','--partition=ambit','--nodes=1',
              '--ntasks=1','--time=00:01:00','--output=/dev/null', input=script).split(';')[0]
assert job.isdecimal()
for _ in range(30):
    def lookup(option):
        return subprocess.run(['sacct','-j',job,option],text=True,capture_output=True).stdout
    batch, environment = lookup('--batch-script'), lookup('--env-vars')
    state = command('sacct','-X','-nP','-j',job,'-o','JobIDRaw,State,ExitCode')
    if script.strip() in batch and 'AMBIT_ACCOUNTING_CONTROL='+marker in environment.splitlines() and state==job+'|COMPLETED|0:0':
        break
    time.sleep(2)
else:
    raise RuntimeError(f'Accounting verification failed for {job}, state={state!r}')
print(json.dumps(dict(job=job,state=state,batch_script=batch,environment_match='AMBIT_ACCOUNTING_CONTROL='+marker)))
