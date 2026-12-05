"""Run one predeclared P3b block at a time through the site's trusted wrapper."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time

from .isc_perf_p3b_report import qualify, read_block
from .isc_perf_probe import START, STOP


ROOT = Path('temp/isc-p3b')
LIMIT = 'white-lion-node1,white-lion-login'
ADMIN = 'white-lion-mgmt,white-lion-login,' + ','.join(f'white-lion-node{i}' for i in range(1,6))
WRAPPER = './deploy/ansible/run_white_lion_ansible.sh'


def play(book, args, limit, log):
    with log.open('xb') as stream:
        completed = subprocess.run([WRAPPER,'deploy/ansible/'+book,*args],stdout=stream,
                                   stderr=subprocess.STDOUT,env=dict(os.environ,AMBIT_ANSIBLE_LIMIT=limit))
    if completed.returncode:
        raise RuntimeError(f'{book} failed; see {log}')


def witness(action, attempt):
    folder = ROOT/f'placement-{action}-{attempt}'
    folder.mkdir()
    play('isc_perf_p3b_placement.yml',['-e',f'action={action}','-e',f'p3b_export={folder.resolve()}'],ADMIN,
         folder/'ansible.log')


def measurements(placement, attempt):
    for phase in ('rate','micro'):
        if not START <= time.time() < STOP-120:
            raise TimeoutError('no time for another measurement block')
        folder = ROOT/f'{phase}-{placement}-{attempt}'
        folder.mkdir()
        play('isc_perf_p3b_run.yml',['-e',f'phase={phase}','-e',f'placement={placement}','-e',f'attempt={attempt}'],
             LIMIT,folder/'ansible.log')
        for host in LIMIT.split(','):
            rows = read_block(folder/f'{host}.tar.gz',json.loads((ROOT/'staged'/f'{host}.json').read_bytes()))
            if len(rows)!=24:
                raise RuntimeError(f'{host} {phase} has {len(rows)} of 24 scheduled arms')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('placement',choices=('shared','reserved'))
    parser.add_argument('attempt')
    args = parser.parse_args()
    if not args.attempt.isalnum() or len(args.attempt)>6:
        raise ValueError('invalid attempt label')
    if missing := qualify(ROOT):
        raise ValueError(f'outstanding minimal qualifications: {sorted(missing)}')
    if not START <= time.time() < STOP-120:
        raise TimeoutError('window unavailable for a new placement')
    if args.placement=='reserved':
        try:
            witness('reserve',args.attempt)
            measurements(args.placement,args.attempt)
        finally:
            witness('restore',args.attempt)
    else:
        measurements(args.placement,args.attempt)
