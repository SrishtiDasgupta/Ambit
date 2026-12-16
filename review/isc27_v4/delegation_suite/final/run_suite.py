"""One event-driven qualification and repetition sequence. Commands run to completion."""
import json
from pathlib import Path
import subprocess
import sys
import time

from block_gate import assess
from freeze import HERE, REPO, verify
from prepare import save
from report_block import totals
from verify_window import parity
from window_report import assemble

LOCK = REPO/'review/isc27_v4/final_lammps/exclusivity/locked.sh'
BASE = REPO/'temp/final-lammps-dispatch/temp/isc-campaign-shell-f23r11797376085/controls.pyz'


def run(args):
    subprocess.run(args,cwd=REPO,check=True)


def publish(block,report):
    package=HERE/'results'/block.parent.name/block.name
    package.mkdir(parents=True,exist_ok=False)
    save(package/'report.json',report)
    for gates in sorted(block.rglob('rq4-gates.json')):
        target = package/gates.relative_to(block)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(gates.read_bytes())
    for name in ('freeze.json','frozen-scope.json'):
        (package/name).write_bytes((HERE/name).read_bytes())
    run(['git','add','-f','--',package])
    run(['git','commit','--only','-m','Publish delegation suite '+block.name,'--',package])
    run(['git','push','private','HEAD:isc27-v4-scenarios'])


def verify_pair(block,w):
    out=block/'tagged'/w
    phase='tagged/'+w
    before=json.loads((block/'untagged'/w/'realization.json').read_bytes())['parity']
    after=json.loads((out/'realization.json').read_bytes())['parity']
    if before!=after:raise ValueError('realization parity mismatch '+phase)
    def base_verdicts(folder):
        return {(r['unit'],r['view']):r['verdict'] for r in json.loads((folder/'verdicts.json').read_bytes())
                if r['view'] in ('AMBIT','V1','V2','V3','V4')}
    if base_verdicts(block/'untagged'/w)!=base_verdicts(out):
        raise ValueError('view verdict parity mismatch '+phase)


def main(root, completed_untagged=None, completed_tagged=None, *, qualified=None):
    verify(HERE/'freeze.json')
    root.mkdir(mode=0o700,parents=True,exist_ok=False)
    initial={}
    if qualified is not None:
        checked=assess(qualified)
        if not checked['passed'] or checked!=json.loads((qualified/'report.json').read_bytes()):
            raise ValueError('offline qualification mismatch')
        if (qualified/'freeze.json').read_bytes()!=(HERE/'freeze.json').read_bytes():
            raise ValueError('measurement freeze differs from qualification')
    for number in range(1 if qualified else 0,6):
        block=root/('qualification' if number==0 else f'repetition-{number}')
        block.mkdir()
        scores=[]
        phase='preflight'
        try:
            for arm in (('untagged','tagged') if number==0 else ('tagged',)):
                (block/arm).mkdir()
                for w in 'ABCDE':
                    phase=arm+'/'+w
                    previous = completed_untagged if arm=='untagged' else completed_tagged
                    if number==0 and previous is not None and (previous/w/'verdicts.json').is_file():
                        # Reuse completed windows only after validating their archives and
                        # replaying the frozen scorer against their original exports.
                        import shutil
                        from verify_window import verify as verify_sources
                        from report_block import score_window
                        from suite import scope
                        prior=previous/w
                        info=json.loads((prior/'realization.json').read_bytes())
                        raw=Path(info['raw'])
                        verify_sources(raw, info['planned_calls'], info['archive_digests'], info['storage'])
                        rows=[r for r in scope() if r['window']==w]
                        if arm=='untagged':
                            for r in rows:r['views']=[v for v in r['views'] if not v.startswith('V5-')]
                        result=score_window(rows,json.loads((prior/'truth.json').read_bytes()),
                                            json.loads((prior/'exports.json').read_bytes()))
                        if result!=json.loads((prior/'verdicts.json').read_bytes()):
                            raise ValueError('saved verdict mismatch '+phase)
                        if arm=='untagged':initial[w]=raw/'operator-plan.json'
                        shutil.copytree(prior,block/arm/w)
                        if arm=='tagged':verify_pair(block,w)
                        print('Verified saved',phase,flush=True)
                        scores.extend(result)
                        continue
                    stamp=str(time.time_ns())
                    tag='f23e2e'+stamp
                    label='suite-'+stamp+'-'+w.lower()
                    raw=REPO/'temp'/('isc-campaign-shell-'+tag)
                    out=block/arm/w
                    args=[sys.executable,HERE/'prepare.py',raw,BASE,tag,label,w]
                    if arm=='tagged':
                        args.append('--tagged')
                        if number==0:
                            args.extend(['--paired-contents',initial[w]])
                    else:
                        initial[w]=raw/'operator-plan.json'
                    run(args)
                    print('Beginning',block.name,phase,label,flush=True)
                    run(['bash',LOCK,label,'bash',HERE/'run_capture.sh',tag,label,out])
                    assemble(w,raw,out)
                    scores.extend(json.loads((out/'verdicts.json').read_bytes()))
                    if number==0 and arm=='tagged':
                        verify_pair(block,w)
            if number==0:
                phase='fail-open'
                run(['bash',LOCK,'suite-watchdog-'+str(time.time_ns()),'bash',HERE/'watchdog_control.sh',block])
                report=assess(block)
            else:
                report=dict(passed=True,counts=totals(scores),verdicts=scores)
        except Exception as error:
            report=dict(passed=False,phase=phase,error=str(error),completed_verdicts=scores)
        save(block/'report.json',report)
        publish(block,report)
        if not report['passed']:raise SystemExit('Qualification or repetition stopped: '+str(block))


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--qualified':
        main(Path(sys.argv[3]).resolve(),qualified=Path(sys.argv[2]).resolve())
    else:
        main(*(Path(arg).resolve() for arg in sys.argv[1:]))
