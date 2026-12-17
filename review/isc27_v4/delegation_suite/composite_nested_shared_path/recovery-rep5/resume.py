"""Continue only the final composite repetition after a pre-dispatch stop."""
import sys
from pathlib import Path
import json
import os
import secrets
import subprocess

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run_case import HERE, REPO, arm, publish, run, save
from window_report import storage_samples

def main():
    report=Path(__file__).with_name('storage.log')
    rows=storage_samples(report.read_text())
    if not all(row['pass'] for row in rows):
        raise ValueError('storage preflight failed')
    for name in ['qualification-validator-v2','repetition-1','repetition-2','repetition-3','repetition-4']:
        p=HERE/'results'/name/'result.json'
        published=subprocess.check_output(['git','show','refs/remotes/private/isc27-v4-scenarios:'+str(p.relative_to(REPO))],cwd=REPO)
        if p.read_bytes()!=published or json.loads(published)!={'passed':True,'parity':True}:
            raise ValueError('missing published completion '+name)
    for n in (5,):
        for manifest in ('qualification.sha256','projection.sha256'):
            run(['shasum','-a','256','-c',HERE/manifest])
        p=HERE/'results'/f'repetition-{n}'
        p.mkdir(exist_ok=False)
        try:
            seed=secrets.token_hex(24)
            plain=arm(p,'untagged',seed)
            tagged=arm(p,'tagged',seed)
            if plain!=tagged:raise ValueError('non-tag view parity mismatch')
            save(p/'result.json',dict(passed=True,parity=True))
        except Exception as exc:
            save(p/'stop.json',dict(reason=str(exc)))
            publish(p)
            raise
        publish(p)
    for name in ('followup','variants'):
        run(['launchctl','bootstrap',f'gui/{os.getuid()}',REPO/'temp'/f'rq4-final-{name}.plist'])

if __name__=='__main__':main()
