"""One paired G qualification only. Preserve and publish any stop."""
import json
import sys
import time
from pathlib import Path
from freeze import HERE,REPO,manifest,sha
from run_suite import BASE,LOCK,run,verify_pair
from prepare import save
from suite import window_scope
from window_report import assemble,read

def g_manifest():
    result=manifest()
    result.update(rows=window_scope('G'),repetitions=0,qualification_arms=['untagged','tagged'],
                  fail_open='previously qualified; unchanged')
    result['files']['g-expected-causes.json']=sha(HERE/'g-expected-causes.json')
    return result

def verify_freeze():
    if g_manifest()!=read(HERE/'g-freeze.json'):raise ValueError('G freeze mismatch')

def main(root):
    verify_freeze()
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    package=HERE/'results'/root.name
    package.mkdir()
    phase='prepare'
    results={}
    try:
        for arm in ('untagged','tagged'):
            phase=arm
            stamp=str(time.time_ns())
            tag='f23e2e'+stamp
            label='suite-'+stamp+'-g'
            raw=REPO/'temp'/('isc-campaign-shell-'+tag)
            out=root/arm/'G'
            out.parent.mkdir()
            args=[sys.executable,HERE/'prepare.py',raw,BASE,tag,label,'G']
            if arm=='tagged':args.extend(['--tagged','--paired-contents',initial])
            run(args)
            initial=raw/'operator-plan.json'
            print('Starting G qualification',arm,label,flush=True)
            run(['bash',LOCK,label,'bash',HERE/'run_capture.sh',tag,label,out])
            assemble('G',raw,out)
            results[arm]=read(out/'verdicts.json')
        phase='parity'
        verify_pair(root,'G')
        host_time=lambda arm: {r['unit']:r['verdict'] for r in results[arm] if r['view']=='host/time'}
        if host_time('untagged')!=host_time('tagged'):
            raise ValueError('host/time parity mismatch')
        report=dict(passed=True,arms=results)
    except Exception as error:
        report=dict(passed=False,phase=phase,error=str(error),completed=results)
    save(package/'report.json',report)
    (package/'g-freeze.json').write_bytes((HERE/'g-freeze.json').read_bytes())
    run(['git','add','-f','--',package])
    run(['git','commit','--only','-m','Publish window G qualification','--',package])
    run(['git','push','private','HEAD:isc27-v4-scenarios'])
    if not report['passed']:raise SystemExit(report['error'])

if __name__=='__main__':main(Path(sys.argv[1]).resolve())
