"""Operate the fixed cavity qualification with an isolated numerical checker."""
from __future__ import annotations

from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import re
import runpy
import shlex
import subprocess
import sys
import time
from types import ModuleType


NODES = tuple(f'white-lion-node{n}' for n in range(4, 8))
BASE = Path('/nfshome/user_srishti')
BUILD = BASE / 'ambit-cavity-re400-v01-build-003/output'
IMAGE = '/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'
IMAGE_SHA256 = 'a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4'
TERMINAL = {'BOOT_FAIL', 'CANCELLED', 'COMPLETED', 'DEADLINE', 'FAILED', 'NODE_FAIL', 'OUT_OF_MEMORY',
            'PREEMPTED', 'REVOKED', 'TIMEOUT'}

EXECUTOR = r'''
from hashlib import sha256
import json, os, pwd, socket, stat, subprocess, sys, time
from pathlib import Path

data = json.load(sys.stdin)
group = Path(data['scope'])
if os.geteuid() != 0 or group.parent != Path('/sys/fs/cgroup') or not group.name.startswith('ambit-noaa-obs-stage-'):
    raise ValueError('invalid observer scope')
fd = os.open(group, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
try:
    info = os.fstat(fd)
    if info.st_uid != 0 or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise ValueError('untrusted scope')
    with os.fdopen(os.open('cgroup.procs', os.O_WRONLY | os.O_NOFOLLOW, dir_fd=fd), 'w') as members:
        members.write(str(os.getpid()))
finally:
    os.close(fd)
if Path('/proc/self/cgroup').read_text().splitlines() != ['0::/' + group.name]:
    raise ValueError('login preparation outside the instrumented scope')
user = pwd.getpwnam('user_srishti')
os.initgroups(user.pw_name, user.pw_gid)
os.setgid(user.pw_gid)
os.setuid(user.pw_uid)
def witness():
    return dict(pid=os.getpid(), boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                host=socket.gethostname(), boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME))
start = witness()
amount = 0
if data['copy']:
    source, target = map(Path, data['copy'])
    payload = source.read_bytes()
    if sha256(payload).hexdigest() != data['seed_sha256']:
        raise ValueError('seed copy digest disagrees')
    with target.open('xb') as stream:
        amount = stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
        os.fchmod(stream.fileno(), 0o444)
    if amount != len(payload):
        raise ValueError('short seed copy')
end = witness()
with Path(data['preparation_path']).open('x') as stream:
    json.dump(dict(begin=start, end=end, seconds=(end['boot_ns']-start['boot_ns']) / 1e9,
                   bytes=amount, copy=data['copy'], seed_sha256=data['seed_sha256']), stream)
with Path(data['submission_path']).open('x') as stream:
    result = subprocess.run(data['argv'], cwd='/', env={'PATH': '/usr/bin:/bin', 'TZ': 'UTC',
                            'HOME': user.pw_dir, 'USER': user.pw_name}, capture_output=True, text=True, timeout=30)
    json.dump(dict(argv=data['argv'], rc=result.returncode, stdout=result.stdout, stderr=result.stderr), stream)
'''

SHIM = '''set -eu
nonce=$1
shift
for value in "${SLURM_JOB_ID-}" "${SLURM_STEP_ID-}" "${SLURM_LOCALID-}"; do
  case "$value" in ''|*[!0-9]*) exit 64;; esac
done
[[ $SLURM_LOCALID == 0 || $SLURM_LOCALID == 1 ]] || exit 64
[[ $nonce =~ ^[0-9a-f-]{36}$ ]] || exit 64
shared=/dev/shm/ambit-cavity-step-${SLURM_JOB_ID}-${SLURM_STEP_ID}
if [[ $SLURM_LOCALID == 0 ]]; then
  (umask 077; mkdir -m 700 -- "$shared"; printf '%s\\n' "$nonce" > "$shared/ready.tmp")
  mv -- "$shared/ready.tmp" "$shared/ready"
else
  for (( i=0; i<60; i++ )); do
    [[ ! -f $shared/ready ]] || break
    sleep 0.5
  done
  IFS= read -r ready < "$shared/ready"
  [[ $ready == "$nonce" ]] || exit 66
fi
[[ ! -L $shared && $(stat -c %u -- "$shared") == $(id -u) && $(stat -c %a -- "$shared") == 700 ]] || exit 67
for key in APPTAINER_BIND APPTAINER_BINDPATH APPTAINER_MOUNT SINGULARITY_BIND SINGULARITY_BINDPATH SINGULARITY_MOUNT; do
  [[ ! -v $key ]] || exit 72
done
for key in SLURM_PROCID SLURM_JOB_ID SLURM_STEP_ID PMI_RANK PMI_SIZE PMI_FD PMI_JOBID; do
  [[ ! -v $key ]] || export "APPTAINERENV_$key=${!key}"
done
program=$1
action=$2
shift 2
rank_rc=0
"$program" "$action" --scratch /dev/shm --workdir "$shared" "$@" || rank_rc=$?
(umask 077; : > "$shared/done-$SLURM_LOCALID")
if [[ $SLURM_LOCALID == 0 ]]; then
  while [[ ! -f $shared/done-1 ]]; do sleep 0.5; done
  rm -rf -- "$shared"
fi
exit "$rank_rc"
'''


def put(path, payload, mode=0o444):
    with path.open('xb') as stream:
        stream.write(payload)
        os.fchmod(stream.fileno(), mode)


def save(path, value):
    put(path, (json.dumps(value, sort_keys=True, allow_nan=False) + '\n').encode())


def digest(path):
    value = sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def accounting(job):
    fields = ('JobIDRaw', 'State', 'ExitCode', 'Submit', 'Eligible', 'Start', 'End', 'ElapsedRaw', 'NTasks', 'NodeList')
    raw = subprocess.check_output(['/usr/bin/sacct', '-j', job, '-n', '-P', '-o', ','.join(fields)],
                                  text=True, env={**os.environ, 'TZ': 'UTC'}, timeout=20)
    return [dict(zip(fields, line.split('|'))) for line in raw.splitlines()]


def wait_for_job(job):
    deadline = time.monotonic() + 900
    while time.monotonic() < deadline:
        rows = accounting(job)
        if any(row['JobIDRaw'] == job and row['State'].split()[0] in TERMINAL for row in rows):
            return rows
        time.sleep(1)
    raise TimeoutError(f'Slurm job {job} needs reconciliation')


def duration(begin, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(begin)).total_seconds()


def run_case(context, case_name, profile, route, grid, seed=None):
    root, contract, reference, site, checker, scope, user = context
    case = root / case_name
    project, staged, work, scratch, launcher = (case / name for name in ('project', 'view/job-inputs', 'work', 'scratch', 'launch'))
    for folder in (project, staged, work, scratch, launcher):
        folder.mkdir(parents=True)
    for folder in (staged, work, scratch, launcher):
        os.chown(folder, user.pw_uid, user.pw_gid)
    put(project / 'visibility-witness', b'approved cavity project\n')
    put(staged / 'stage-marker', b'cavity stage\n')
    if seed:
        path = Path(seed['path'])
        if digest(path) != seed['sha256']:
            raise ValueError('coarse solution differs from its sealed artifact')
        os.link(path, project / 'seed.petsc')
        save(project / 'seed.json', seed)

    seed_view = {'direct': '/shared-project/seed.petsc', 'staged': '/job-inputs/seed.petsc'}.get(route)
    science = ['/petsc-build/cavity', '-options_file', '/contract/petsc.options', '-ambit_grid', str(grid)]
    if seed_view:
        science += ['-ambit_seed', seed_view, '-ambit_seed_grid', str(seed['grid'])]
    if route == 'preflight':
        science = ['/petsc-build/cavity', '-ambit_preflight']
    binds = (*site.approved_mounts(profile, staged, project, site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
             f'{BUILD}:/petsc-build:ro', f'{contract}:/contract:ro', f'{work}:/work:rw', f'{scratch}:/scratch:rw')
    runtime = ['/usr/bin/apptainer', 'exec', '--contain', '--cleanenv', '--no-eval', '--no-home',
               '--no-mount', 'home,cwd,hostfs,bind-paths', '--pwd', '/work']
    for bind in binds:
        runtime.extend(('--bind', bind))
    runtime += [IMAGE, '/usr/bin/python3', '-I', '-B', '/contract/worker.py', profile, str(project), *science]
    step = [site.FLEXCLUSTER_SRUN, 'noaa-allow', '--mpi=pmi2', '--nodes=4', '--ntasks=8', '--ntasks-per-node=2',
            '--cpus-per-task=1', '--cpu-bind=cores', '--', '/usr/bin/bash', '-c', SHIM, 'ambit-rank']
    put(case / 'solve.sbatch', ('#!/usr/bin/bash\nset -eu\n'
        'IFS= read -r nonce < /proc/sys/kernel/random/uuid\nexec ' + shlex.join(step) + ' "$nonce" '
        + shlex.join(runtime) + '\n').encode())
    argv = ['/usr/bin/sbatch', '--parsable', '--export=NIL', '--nodes=4', '--ntasks=8', '--ntasks-per-node=2',
            '--cpus-per-task=1', '--mem=3072M', '--time=00:10:00', f'--nodelist={",".join(NODES)}',
            f'--job-name=ambit-cavity-{case_name}', f'--chdir={work}', f'--output={work}/slurm.stdout',
            f'--error={work}/slurm.stderr', str(case / 'solve.sbatch')]
    prep_path, submit_path = launcher / 'preparation.json', launcher / 'submission.json'
    copy = [str(project / 'seed.petsc'), str(staged / 'seed.petsc')] if route == 'staged' else None
    request = dict(argv=argv, scope=scope, copy=copy, preparation_path=str(prep_path),
                   submission_path=str(submit_path), seed_sha256=seed['sha256'] if seed else None)
    row = dict(case=case_name, grid=grid, profile=profile, route=route, seed=seed, scientific_argv=science,
               launch=dict(step=step, runtime=runtime, sbatch=argv, step_local_shm=True), work=str(work), job_id=None)
    save(case / 'intent.json', row)
    started = time.monotonic()
    try:
        child = subprocess.run(['/usr/bin/python3.10', '-I', '-S', '-B', '-c', EXECUTOR], input=json.dumps(request),
                               capture_output=True, text=True, timeout=60, cwd='/')
        row['preparation'] = json.loads(prep_path.read_bytes()) if prep_path.exists() else None
        row['submission'] = json.loads(submit_path.read_bytes()) if submit_path.stat().st_size else None
        if child.returncode or not row['submission']:
            raise RuntimeError(f'login executor failed or submission status is unknown: {child.stderr}')
        submission = row['submission']
        match = re.fullmatch(r'(\d+)(?:;[^\n]+)?\s*', submission['stdout'])
        if not match:
            raise RuntimeError(f'Slurm refused or did not confirm submission: {submission["stderr"]}')
        job = row['job_id'] = match[1]
        rows = row['accounting'] = wait_for_job(job)
        [batch] = [record for record in rows if record['JobIDRaw'] == job]
        scientific_steps = [record for record in rows if record['JobIDRaw'] == f'{job}.0']
        row['views'] = [json.loads(p.read_bytes()) for p in sorted(work.glob('view-*.json'))]
        row['mounts_verified'] = (len(row['views']) == 8 and all(view['valid'] for view in row['views'])
                                  and sorted(view['rank'] for view in row['views']) == list(range(8))
                                  and Counter(view['host'] for view in row['views']) == dict.fromkeys(NODES, 2))
        row['shared_memory_verified'] = all(
            len({(v['shared_memory']['device'], v['shared_memory']['root']) for v in row['views']
                 if v['host'] == host and v.get('shared_memory')}) == 1
            and sum(bool(v.get('shared_memory')) for v in row['views'] if v['host'] == host) == 2
            for host in NODES)
        if (work / 'solver.json').is_file():
            row['solver_receipt'] = (work / 'solver.json').read_text()
        row['stdout_tail'] = (work / 'slurm.stdout').read_text(errors='replace')[-5000:]
        row['stderr_tail'] = (work / 'slurm.stderr').read_text(errors='replace')[-5000:]
        row['timings'] = dict(preparation_seconds=row['preparation']['seconds'],
                              scheduler_wait_seconds=duration(batch['Submit'], batch['Start']) if batch['Start'] != 'Unknown' else None,
                              step_seconds=int(scientific_steps[0]['ElapsedRaw']) if scientific_steps else None)
        if (batch['State'] != 'COMPLETED' or batch['ExitCode'] != '0:0' or not row['mounts_verified'] or not row['shared_memory_verified']
                or len(scientific_steps) != 1 or scientific_steps[0]['NTasks'] != '8'):
            raise ValueError('Slurm failed or the worker policy was not verified')
        if route == 'preflight':
            if 'AMBIT_MPI_PREFLIGHT ranks=8 rank_sum=28' not in row['stdout_tail']:
                raise ValueError('MPI collective preflight did not pass')
        else:
            check_start = time.monotonic()
            row['verdict'] = checker['verify'](work, reference, job, grid,
                                               (staged if copy else project) / 'seed.petsc' if seed_view else None,
                                               seed['grid'] if seed_view else None)
            row['timings']['validation_seconds'] = time.monotonic() - check_start
            (work / 'solution.petsc').chmod(0o444)
            (work / 'initial.petsc').chmod(0o444)
    except (RuntimeError, TimeoutError, subprocess.SubprocessError) as error:
        row.update(failure=str(error), stop=True)
    except (FileNotFoundError, ValueError) as error:
        row.update(failure=str(error), stop=row['job_id'] is None)
    row['total_seconds'] = time.monotonic() - started
    save(case / 'result.json', row)
    return row


def main():
    label, scope = sys.argv[1:]
    allowed = ('ambit-worker-profiles-cavity-screen-002', 'ambit-worker-profiles-cavity-matrix',
               'ambit-worker-profiles-cavity-restart-check')
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login' or label not in allowed:
        raise ValueError('unexpected qualification scope')
    data = json.load(sys.stdin)
    plan = data['plan']
    for path, pin in {IMAGE: IMAGE_SHA256, **plan['runtime_pins']}.items():
        if digest(path) != pin:
            raise ValueError(f'mismatched runtime artifact {path}')
    root = BASE / label
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private-checker'
    contract.mkdir()
    private.mkdir(0o700)
    for filename, content in data['sources'].items():
        if sha256(content.encode()).hexdigest() != plan['source_pins'][filename]:
            raise ValueError(f'changed frozen source {filename}')
        folder = private if filename in ('checker.py', 'reference.csv') else contract
        put(folder / filename, content.encode())
    checker = runpy.run_path(str(private / 'checker.py'))
    site = ModuleType('cavity_profile')
    sys.modules[site.__name__] = site
    exec(compile((contract / 'profile.py').read_bytes(), 'profile.py', 'exec'), site.__dict__)
    save(private / 'plan.json', plan)
    context = root, contract, private / 'reference.csv', site, checker, scope, pwd.getpwnam('user_srishti')
    cases, selection = [], None
    for spec in plan['cases']:
        row = run_case(context, spec['name'], spec['profile'], spec['route'], spec['grid'], plan.get('seed'))
        cases.append(row)
        if row.get('stop') or (row['route'] == 'preflight' and row.get('failure')):
            break
        if plan['mode'] == 'screen' and row['route'] != 'preflight':
            verdicts = [c.get('verdict', dict(grid=c['grid'], converged=False, accurate=False))
                        for c in cases if c['route'] != 'preflight']
            selection = checker['first_pair'](verdicts)
            if selection:
                break
    report = dict(root=str(root), plan=plan, cases=cases, pair=selection)
    save(private / 'summary.json', report)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    if any(c.get('stop') or (c['route'] == 'preflight' and c.get('failure')) for c in cases):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
