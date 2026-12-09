"""Qualify observed delivery on eight workers and bind a node6 submission."""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import re
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
LABEL = ROOT.name if re.fullmatch(r'isc-e3-canary[0-9]{2}', ROOT.name) else 'isc-e3-canary01'
SPOOL = Path('/nfshome/user_srishti') / LABEL
GATES = Path('/nfshome/ambit-isc-admission') / LABEL
LOGIN = 'white-lion-login'
WORKERS = tuple(f'white-lion-node{i}' for i in range(1, 9))
ORIGIN = 'white-lion-node6'
CHILD = 'white-lion-node7'


def submission_argv(role: str, parent: str = '') -> list[str]:
    nodes = WORKERS if role == 'parent' else (CHILD,)
    argv = ['/usr/bin/sbatch', '--parsable', '--export=NIL', '--time=00:12:00',
            '--reservation=ambit-e3-20261209',
            f'--nodes={len(nodes)}', f'--ntasks={len(nodes)}', '--ntasks-per-node=1', '--cpus-per-task=1',
            '--nodelist=' + ','.join(nodes), '--mem=1024M', f'--job-name={LABEL}-{role}', f'--chdir={SPOOL}',
            f'--output={SPOOL}/{role}-%j.out', f'--error={SPOOL}/{role}-%j.err']
    if parent:
        argv.extend((f'--dependency=afterok:{parent}', '--kill-on-invalid-dep=yes'))
    argv.append(str(SPOOL / f'{role}.sbatch'))
    return argv


def submit(role: str, parent: str = '') -> str:
    argv = submission_argv(role, parent)
    reply = subprocess.check_output(argv, text=True, timeout=30)
    match = re.fullmatch(r'([1-9][0-9]*)(?:;[^;\s]+)?\n', reply)
    if not match:
        raise ValueError(f'{role}: unexpected Slurm submission reply')
    (SPOOL / f'{role}-submit.json').write_text(json.dumps(dict(job=match[1], argv=argv, reply=reply,
           host=os.uname().nodename, parent=parent, rank=os.environ.get('SLURM_PROCID')), sort_keys=True))
    return match[1]


def accounting(job: str) -> list[list[str]]:
    deadline = time.monotonic() + 740
    while time.monotonic() < deadline:
        raw = subprocess.check_output(['/usr/bin/sacct', '-nP', '-j', job, '-o',
                                       'JobIDRaw,State,ExitCode,NTasks,NodeList'], text=True, timeout=15)
        rows = [line.split('|') for line in raw.splitlines()]
        if any(r[:3] == [job, 'COMPLETED', '0:0'] for r in rows):
            return rows
        if any(r[0] == job and r[1] in {'FAILED', 'NODE_FAIL', 'TIMEOUT', 'CANCELLED'} for r in rows):
            raise ValueError(f'{job}: failed Slurm accounting: {rows}')
        time.sleep(2)
    raise TimeoutError(f'{job}: no complete accounting')


def fence(nodes: tuple[str, ...]) -> str:
    return ('for host in ' + ' '.join(nodes) + '; do\n'
            f'  marker={GATES}/$SLURM_JOB_ID/$host\n'
            '  for ((i=0;i<600;i++)); do\n'
            '    if [[ -r "$marker" ]] && [[ $(<"$marker") == "$SLURM_JOB_ID" ]]; then break; fi\n'
            '    sleep 1\n'
            '  done\n'
            '  [[ -r "$marker" ]] && [[ $(<"$marker") == "$SLURM_JOB_ID" ]] || exit 70\n'
            'done\n')


def execute(mode: str) -> None:
    if mode == 'worker-submit':
        if os.uname().nodename != ORIGIN or os.environ.get('SLURM_PROCID') != '0':
            raise ValueError('worker-origin control ran outside the named rank on node6')
        submit('child', os.environ['SLURM_JOB_ID'])
        return
    if mode == 'rank':
        print(json.dumps({key: os.environ[key] for key in ('SLURM_PROCID', 'SLURM_JOB_ID', 'SLURM_STEP_ID')}
                         | {'host': os.uname().nodename}, sort_keys=True))
        return
    if mode != 'controller' or os.uname().nodename != LOGIN:
        raise ValueError('invalid canary mode')
    helper = ['/usr/bin/python3.10', '-I', '-S', '-B', str(SPOOL / 'control.py')]
    for role, nodes in (('parent', WORKERS), ('child', (CHILD,))):
        main = ['/usr/bin/srun', f'--nodes={len(nodes)}', f'--ntasks={len(nodes)}', '--ntasks-per-node=1',
                '--mpi=none', f'--output={SPOOL}/{role}-rank-%t.json', *helper, 'rank']
        body = fence(nodes) + shlex.join(main) + '\n'
        if role == 'parent':
            body += shlex.join(['/usr/bin/srun', '--nodes=1', '--ntasks=1', f'--nodelist={ORIGIN}',
                               '--mpi=none', *helper, 'worker-submit']) + '\n'
        (SPOOL / f'{role}.sbatch').write_text('#!/bin/bash\n#SBATCH --exclusive\nset -euo pipefail\n' + body)
    parent = submit('parent')
    parent_accounting = accounting(parent)
    child = json.loads((SPOOL / 'child-submit.json').read_bytes())
    child_accounting = accounting(child['job'])
    runs = {}
    for role, job, rows, hosts in (('parent', parent, parent_accounting, WORKERS),
                                   ('child', child['job'], child_accounting, (CHILD,))):
        ranks = [json.loads((SPOOL / f'{role}-rank-{i}.json').read_bytes()) for i in range(len(hosts))]
        if ({r['host'] for r in ranks} != set(hosts)
                or any((r['SLURM_PROCID'], r['SLURM_JOB_ID'], r['SLURM_STEP_ID']) != (str(i), job, '0')
                       for i, r in enumerate(ranks))):
            raise ValueError(f'{role}: independent rank witness mismatch')
        runs[role] = dict(submission=json.loads((SPOOL / f'{role}-submit.json').read_bytes()), ranks=ranks,
                          accounting=rows)
    (SPOOL / 'controller-result.json').write_text(json.dumps(runs, sort_keys=True))


class Ready:
    def __init__(self, host: str):
        self.host = host

    def begin(self, job: str, _binding: dict) -> None:
        from isc_scope_s1_live import ready_directory
        from session import write_new
        ready_directory(GATES / job)
        write_new(GATES / job / self.host, (job + '\n').encode(), 0o444)

    def poll(self) -> None:
        pass


def operator() -> dict:
    sys.path[:0] = [str(ROOT / 'runtime.pyz'), str(ROOT)]
    import isc_e2b_site as site
    import isc_scope_s1_live as supervisor
    from isc_scope_e1_live import command, continuation_evidence, wait_for
    from session import write_new
    from src.ambit.isc_e1a_binding import parse_snapshot
    from src.ambit.isc_transitive_scope import ArchiveAdmission

    host = os.uname().nodename
    if os.geteuid() != 0 or host not in (LOGIN, *WORKERS):
        raise ValueError('unexpected canary operator')
    authority = supervisor.authority_directory(GATES)
    account = pwd.getpwnam('user_srishti')
    if host == LOGIN:
        site.fresh_predecessor('default', LABEL, host)
        SPOOL.mkdir(mode=0o700)
        os.chown(SPOOL, account.pw_uid, account.pw_gid)
        write_new(SPOOL / 'control.py', Path(__file__).read_bytes(), 0o444)
        (ROOT / 'control-input.json').touch()
        supervisor.LABEL, supervisor.SPOOL, supervisor.GATES = LABEL, SPOOL, GATES
        return supervisor.controller(ROOT, timeout=1100)
    authorizer = ArchiveAdmission(authority)
    reports = {}
    parent_job = None
    for role in (('parent', 'child') if host == CHILD else ('parent',)):
        selected = ROOT
        if role == 'child':
            selected = ROOT.with_name(LABEL + '-child')
            selected.mkdir(mode=0o755)
            for leaf in ('runtime.pyz', 'observer.so', 'staged.json', 'poll100.so', 'cadence.json', 'pins.json'):
                original = ROOT / ('staged-source.json' if leaf == 'staged.json' else leaf)
                os.link(original, selected / leaf)
        site.ROOT = selected
        site.fresh_predecessor('default', selected.name, host)
        desired_nodes = WORKERS if role == 'parent' else (CHILD,)
        last_admission = {}

        def discover():
            ids = command('/usr/bin/squeue', '--noheader', '--user', account.pw_name, '--name', f'{LABEL}-{role}',
                          '--states', 'RUNNING', '--format=%i').split()
            if not ids:
                return None
            job, = ids
            raw = command('/usr/bin/scontrol', '--oneliner', 'show', 'job', job)
            row = parse_snapshot(raw)
            expression = re.search(r'(?:^| )NodeList=([^ ]+)', raw)
            if ((row['job'], row['uid'], row['name'], row['command'], row['workdir']) !=
                    (job, account.pw_uid, f'{LABEL}-{role}', str(SPOOL / f'{role}.sbatch'), str(SPOOL))
                    or expression is None or set(command('/usr/bin/scontrol', 'show', 'hostnames', expression[1]).split()) != set(desired_nodes)
                    or 'Reservation=ambit-e3-20261209' not in raw.split()):
                raise ValueError(f'{role}: unexpected scheduler identity or allocation')
            decision = authorizer.examine(row, dependency_evidence=continuation_evidence if role == 'child' else None,
                                          required_parent=parent_job)
            last_admission.update(scheduler=row, decision=decision)
            return (row, decision) if decision['admitted'] else None

        try:
            job, verdict = wait_for(discover, seconds=480)
        except TimeoutError as error:
            raise TimeoutError(json.dumps(dict(role=role, last_admission=last_admission), sort_keys=True)) from error
        reports[role] = dict(site.worker_capture(job, verdict, authority, Ready(host)), decision=verdict,
                             scheduler=job)
        if role == 'parent':
            parent_job = job['job']
    return dict(host=host, captures=reports)


if __name__ == '__main__':
    if ROOT.name != LABEL:
        raise ValueError('invalid canary workspace')
    if len(sys.argv) > 1:
        execute(sys.argv[1])
    else:
        print(json.dumps(operator(), sort_keys=True))
