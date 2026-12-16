"""Release qualification prerequisite. Re-enter suite qualification at A only after F passes."""
import json
from pathlib import Path
import sys
import time
from freeze import HERE, REPO, verify
from prepare import save
from run_suite import BASE, LOCK, main, publish, run

def qualify(directory):
    verify(HERE/'freeze.json')
    block=directory/'worker-qualification'
    block.mkdir(parents=True,exist_ok=False)
    stamp=str(time.time_ns())
    tag='f23e2e'+stamp
    label='suite-'+stamp+'-f'
    bundle=REPO/'temp'/('isc-campaign-shell-'+tag)
    try:
        run([sys.executable,HERE/'prepare.py',bundle,BASE,tag,label,'F'])
        run(['bash',LOCK,label,'bash',HERE/'run_capture.sh',tag,label,block/'F'])
        report=json.loads((block/'F/concurrency.json').read_bytes())
    except Exception as error:
        report=dict(passed=False,error=str(error),tag=tag)
    save(block/'report.json',report)
    publish(block,report)
    if not report['passed']:raise SystemExit('Stopped at same-node worker qualification')
    main(directory.with_name(directory.name+'-suite'))

if __name__=='__main__':qualify(Path(sys.argv[1]).resolve())
