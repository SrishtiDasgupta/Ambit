"""Publish paired G qualification before authorizing sequential tagged repetitions."""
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
    result.update(rows=window_scope('G'),repetitions=5,qualification_arms=['untagged','tagged'],
                  fail_open='previously qualified; unchanged')
    result['files']['g-expected-causes.json']=sha(HERE/'g-expected-causes.json')
    return result

def verify_freeze():
    if g_manifest()!=read(HERE/'g-freeze.json'):raise ValueError('G freeze mismatch')

def block(root, arms, qualification):
    verify_freeze()
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    package=HERE/'results'/root.name
    package.mkdir()
    phase='prepare'
    results={}
    try:
        for arm in arms:
            phase=arm
            stamp=str(time.time_ns())
            tag='f23e2e'+stamp
            label='suite-'+stamp+'-g'
            raw=REPO/'temp'/('isc-campaign-shell-'+tag)
            out=root/arm/'G'
            out.parent.mkdir()
            args=[sys.executable,HERE/'prepare.py',raw,BASE,tag,label,'G']
            if arm=='tagged':
                args.append('--tagged')
                if qualification:args.extend(['--paired-contents',initial])
            run(args)
            initial=raw/'operator-plan.json'
            print('Starting',root.name,arm,label,flush=True)
            run(['bash',LOCK,label,'bash',HERE/'run_capture.sh',tag,label,out])
            assemble('G',raw,out)
            results[arm]=read(out/'verdicts.json')
        if qualification:
            phase='parity'
            verify_pair(root,'G')
            host_time=lambda arm: {r['unit']:r['verdict'] for r in results[arm] if r['view']=='host/time'}
            if host_time('untagged')!=host_time('tagged'):
                raise ValueError('host/time parity mismatch')
        report=dict(passed=True,arms=results)
    except Exception as error:
        diagnostics=[]
        for ledger in root.glob('*/G/suite-ledger.jsonl'):
            for line in ledger.read_text().splitlines():
                row=json.loads(line)
                if row['source']=='script-return':
                    output=row['evidence']['payload'].get('output','')
                    diagnostics.extend(x for x in output.splitlines() if x.startswith('ValueError: saved.env line '))
        report=dict(passed=False,phase=phase,error=str(error),validation_errors=diagnostics,completed=results)
    save(package/'report.json',report)
    (package/'g-freeze.json').write_bytes((HERE/'g-freeze.json').read_bytes())
    run(['git','add','-f','--',package])
    run(['git','commit','--only','-m','Publish '+root.name,'--',package])
    run(['git','push','private','HEAD:isc27-v4-scenarios'])
    if not report['passed']:raise SystemExit(report['error'])

def main(root, then_five=False):
    block(root,('untagged','tagged'),True)
    if then_five:
        for i in range(1,6):
            block(root.with_name(root.name+f'-rep-{i}'),('tagged',),False)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('directory',type=Path)
    parser.add_argument('--then-five',action='store_true')
    args=parser.parse_args()
    main(args.directory.resolve(),args.then_five)
