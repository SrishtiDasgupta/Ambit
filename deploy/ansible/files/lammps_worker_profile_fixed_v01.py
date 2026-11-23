"""Run the fixed checkpoint routes once under an operator-owned observer."""

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import socket
import subprocess
import sys
import time


NODES = tuple(f'white-lion-node{n}' for n in range(4, 8))
APP = '/opt/ambit/lammps/bin/lmp'
CHECKPOINT = Path('/nfshome/user_srishti/ambit-private-evidence/wfdiag-20261119-nominal-deterministic/deterministic/workspace/attempts/attempt-1/work/final.restart')
CHECKPOINT_PIN = '59d2eb424772c74650ba47ac76775cfe1dacc819f554fda1c4e79948703eaaad'
IMAGE = Path('/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif')
IMAGE_PIN = 'a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4'
RUNTIME = Path('/usr/bin/apptainer')
RUNTIME_PIN = '97c9235cd1e45a0eb673866431ce76dd7aa8ceb4f682e7b839d2929bebb843e2'
CASES = (('reference', 'reference', 'staged'), ('wide-direct', 'A', 'direct'),
         ('wide-staged', 'A', 'staged'), ('narrow-staged', 'D', 'staged'))
MARKER = b'AMBIT approved checkpoint input view\n'


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def publish(path, value):
    with path.open('x') as stream:
        os.fchmod(stream.fileno(), 0o444)
        json.dump(value, stream, indent=2, sort_keys=True)


def fixed_file(path, data, mode=0o444):
    with path.open('xb') as stream:
        os.fchmod(stream.fileno(), mode)
        stream.write(data)


def migrate(target):
    group = Path(target)
    if group.parent != Path('/sys/fs/cgroup') or not group.name.startswith('ambit-noaa-obs-stage-'):
        raise ValueError('unapproved controller cgroup')
    fd = os.open(group, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted controller cgroup')
        with os.fdopen(os.open('cgroup.procs', os.O_WRONLY | os.O_NOFOLLOW, dir_fd=fd), 'w') as membership:
            membership.write(str(os.getpid()))
    finally:
        os.close(fd)
    if Path('/proc/self/cgroup').read_text().strip() != '0::/' + group.name:
        raise ValueError('controller is outside the configured capture scope')


def witness():
    return dict(pid=os.getpid(), observed_boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
                host=socket.gethostname(), boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip())


def command(argv, **kwargs):
    result = subprocess.run(argv, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kwargs)
    return dict(argv=argv, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)


def qualification_failures(case: dict) -> list[str]:
    failures = []
    if case['submission']['returncode'] != 0:
        failures.append('Slurm job failed')
    if case['verdict']['disposition'] != 'passed':
        failures.append('independent scientific check failed')
    prep = case['preparation']
    if not prep['shared_project_readable'] or not prep['archive']['ok']:
        failures.append('preparation access check failed')
    workers = case['effective_worker_views']
    if sorted(row['rank'] for row in workers) != list(range(8)):
        failures.append('incomplete rank access checks')
    elif case['launch']['profile'] != 'reference' and not all(row['archive']['ok'] for row in workers):
        failures.append('worker external service access check failed')
    inherited = case['inherited_worker_binds']
    if len(inherited) != 8 or any(value is not None for rank in inherited for value in rank.values()):
        failures.append('inherited bind configuration is unverified or present')
    return failures


def run_case(base, case, profile, route, inputs, user, project):
    from src.ambit.lammps_task_oracle import LammpsTaskSpecification, evaluate_lammps_task
    from src.ambit.worker_execution_profiles import approved_mounts
    from src.ambit.workflow_command_execution import CommandEnvironment, ReadOnlyCommandFile
    from src.ambit.workflow_script_submission import step_shared_mpi_argv

    root = base / case
    job_inputs, work, scratch = (root / name for name in ('job-inputs', 'work', 'scratch'))
    root.mkdir(mode=0o755)
    for directory in (job_inputs, work, scratch):
        directory.mkdir(mode=0o755)
    for directory in (work, scratch):
        os.chown(directory, user.pw_uid, user.pw_gid)
        directory.chmod(0o700)
    for filename, data in (('continue.in', inputs['task']), ('check.in', inputs['checker']),
                           ('probe.py', inputs['probe']), ('stage-marker', MARKER)):
        fixed_file(job_inputs / filename, data)

    begin = witness()
    probe_module = {'__name__': 'fixed_prepare_probe'}
    exec(compile(inputs['probe'], 'worker-profile-probe.py', 'exec'), probe_module)
    preparation_access = probe_module['archive_probe']()
    project_readable = sha((project / 'visibility-witness').read_bytes()) == sha(MARKER)
    copy = None
    if route == 'staged':
        checkpoint = (project / 'step-2000.restart').read_bytes()
        if sha(checkpoint) != CHECKPOINT_PIN:
            raise ValueError('approved project checkpoint has changed')
        fixed_file(job_inputs / 'step-2000.restart', checkpoint)
        copy = {'from': str(project / 'step-2000.restart'), 'to': str(job_inputs / 'step-2000.restart'),
                'sha256': CHECKPOINT_PIN, 'bytes': len(checkpoint)}
    prep = dict(begin=begin, end=witness(), copy=copy, checkpoint_sha256=CHECKPOINT_PIN,
                shared_project_readable=project_readable, archive=preparation_access)
    publish(root / 'preparation.json', prep)

    def mount(name, destination):
        path = job_inputs / name
        return ReadOnlyCommandFile(path, sha(path.read_bytes()), destination)

    files = (mount('continue.in', '/inputs/continue.in'), mount('check.in', '/checker/restart.in'))
    if profile == 'reference':
        probe = '/inputs/worker-probe.py'
        restart = '/inputs/step-2000.restart'
        files += (mount('step-2000.restart', restart), mount('stage-marker', '/inputs/reference-marker'), mount('probe.py', probe))
        extra = ()
    else:
        probe = '/job-inputs/probe.py'
        restart = '/shared-project/step-2000.restart' if route == 'direct' else '/job-inputs/step-2000.restart'
        extra = approved_mounts(profile, job_inputs, project)
    env = CommandEnvironment(run_id=f'worker-profile-{case}', runtime=RUNTIME, runtime_sha256=RUNTIME_PIN,
        image=IMAGE, image_sha256=IMAGE_PIN, workspace=work, scratch=scratch, read_only_files=files,
        maximum_seconds=300, maximum_output_bytes=262144)
    task = (APP, '-in', '/inputs/continue.in', '-var', 'checkpoint', restart, '-log', '/work/log.lammps')
    checker = (APP, '-in', '/checker/restart.in', '-log', '/work/restart-validation.log')
    capture_environment = ('import json,os,sys; from pathlib import Path; '
        'keys=("APPTAINER_BIND", "APPTAINER_BINDPATH", "APPTAINER_MOUNT", '
        '"SINGULARITY_BIND", "SINGULARITY_BINDPATH", "SINGULARITY_MOUNT"); '
        'p=Path(sys.argv[1]) / ("inherited-"+os.environ["SLURM_PROCID"]+".json"); '
        'p.open("x").write(json.dumps({key:os.environ.get(key) for key in keys}))')
    prelude = shlex.join(('/usr/bin/python3.10', '-I', '-S', '-c', capture_environment, str(work))) + ' || exit 72\n'
    rank_task = prelude + step_shared_mpi_argv(env, ('/usr/bin/python3', '-I', '-B', probe, profile,
        str(project), sha(MARKER), *task), work=work, scratch=scratch, ranks_per_node=2,
        qualification_read_only_binds=extra)
    rank_check = step_shared_mpi_argv(env, checker, work=work, scratch=scratch, ranks_per_node=2,
        qualification_read_only_binds=extra)

    def step(rank_script):
        argv = ('/usr/bin/srun', '--nodes=4', '--ntasks=8', '--ntasks-per-node=2', '--cpus-per-task=1',
                '--cpu-bind=cores', '--mpi=pmi2', '--export=NONE', '/usr/bin/bash', '-c', rank_script, 'ambit-rank')
        return shlex.join(argv) + ' "$nonce"'

    job = root / 'attempt.sbatch'
    quote = lambda name: shlex.quote(str(work / name))
    content = ('#!/usr/bin/bash', 'set -u', 'IFS= read -r nonce < /proc/sys/kernel/random/uuid || exit 71',
        f'{step(rank_task)} >{quote("task.stdout")} 2>{quote("task.stderr")}',
        'rc=$?', f'printf "%s\\n" "$rc" > {quote("task.rc")}', 'if [ "$rc" -ne 0 ]; then exit "$rc"; fi',
        'IFS= read -r nonce < /proc/sys/kernel/random/uuid || exit 71',
        f'{step(rank_check)} >{quote("check.stdout")} 2>{quote("check.stderr")}',
        'rc=$?', f'printf "%s\\n" "$rc" > {quote("check.rc")}', 'exit "$rc"')
    fixed_file(job, ('\n'.join(content) + '\n').encode())
    argv = ('/usr/bin/setpriv', f'--reuid={user.pw_uid}', f'--regid={user.pw_gid}', '--init-groups', '--reset-env',
            '--', '/usr/bin/sbatch', '--parsable', '--wait', '--nodes=4', '--ntasks=8', '--ntasks-per-node=2',
            '--cpus-per-task=1', '--mem=1024M', '--time=00:04:00', f'--nodelist={",".join(NODES)}',
            f'--job-name=ambit-{case}', f'--chdir={work}', f'--output={work}/batch.stdout',
            f'--error={work}/batch.stderr', str(job))
    launch = dict(profile=profile, route=route, runtime=str(RUNTIME), runtime_sha256=RUNTIME_PIN,
        image=str(IMAGE), image_sha256=IMAGE_PIN, read_only_binds=[*(f'{m.source}:{m.destination}:ro' for m in files), *extra],
        writable_output=f'{work}:/work:rw', network='host-network', sbatch=list(argv), batch_script=str(job),
        batch_sha256=sha(job.read_bytes()), launcher=rank_task, science_argv=task, checker_argv=checker)
    publish(root / 'launch.json', launch)
    submitted = command(argv, timeout=300, cwd='/')
    publish(root / 'submission.json', submitted)
    match = re.fullmatch(r'(\d+)(?:;[^\n]+)?\s*', submitted['stdout'])
    if not match:
        raise ValueError(f'{case} has no verified submission ID. Retained {root}/submission.json.')
    job_id = match[1]
    accounting = command(('/usr/bin/sacct', '-j', job_id, '-n', '-P', '-o', 'JobIDRaw,State,ExitCode,NTasks,NodeList'), timeout=15)
    def read(name):
        path = work / name
        return path.read_bytes() if path.is_file() else None
    specification = LammpsTaskSpecification(**{**inputs['specification'],
        'expected_processor_grid': tuple(inputs['specification']['expected_processor_grid']),
        'input_sha256': sha(inputs['task'])})
    result = evaluate_lammps_task(specification=specification, input_payload=inputs['task'],
        log_payload=read('log.lammps') or b'', final_data_payload=read('final.data'), restart_payload=read('final.restart'),
        restart_validation_log_payload=read('restart-validation.log'),
        restart_validation_returncode=int(read('check.rc') or b'125'),
        restart_validation_stderr_payload=read('check.stderr') or b'',
        execution_returncode=int(read('task.rc') or b'125'), launcher_stderr_payload=read('task.stderr') or b'')
    access = [json.loads(path.read_bytes()) for path in sorted(work.glob('worker-view-*.json'))]
    inherited = [json.loads(path.read_bytes()) for path in sorted(work.glob('inherited-*.json'))]
    summary = dict(job_id=job_id, case=case, launch=launch, preparation=prep, accounting=accounting,
        submission=submitted, verdict=asdict(result), effective_worker_views=access, inherited_worker_binds=inherited,
        diagnostics={name: (read(name) or b'')[-16384:].decode(errors='replace') for name in ('task.stderr', 'check.stderr', 'batch.stderr')},
        output_pins={name: sha(data) for name in ('final.data', 'final.restart', 'log.lammps', 'restart-validation.log')
                     if (data := read(name)) is not None})
    publish(root / 'result.json', summary)
    return summary


def main():
    label, cgroup, pyz, pin = sys.argv[1:]
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login' or not re.fullmatch(r'ambit-worker-profiles-[a-z0-9-]{1,23}', label):
        raise ValueError('invalid qualification host or run identifier')
    if sha(Path(pyz).read_bytes()) != pin or sha(RUNTIME.read_bytes()) != RUNTIME_PIN:
        raise ValueError('qualification runtime pin disagrees')
    sys.path.insert(0, pyz)
    data = json.load(sys.stdin)
    task = data['task'].encode()
    if task.count(b'read_restart /inputs/step-2000.restart') != 1:
        raise ValueError('unexpected continuation fixture')
    task = task.replace(b'read_restart /inputs/step-2000.restart', b'read_restart ${checkpoint}')
    inputs = dict(task=task, checker=data['checker'].encode(), probe=data['probe'].encode(), specification=data['specification'])
    migrate(cgroup)
    user = pwd.getpwnam('user_srishti')
    root = Path('/nfshome') / label
    root.mkdir(mode=0o755)
    publish(root / 'plan.json', dict(cases=CASES, image_sha256=IMAGE_PIN, task_sha256=sha(task), controller=witness()))
    project = root / 'project'
    project.mkdir(mode=0o755)
    origin = CHECKPOINT.read_bytes()
    if sha(origin) != CHECKPOINT_PIN:
        raise ValueError('retained reference checkpoint bytes disagree')
    fixed_file(project / 'step-2000.restart', origin)
    fixed_file(project / 'visibility-witness', MARKER)
    cases = [run_case(root, case, profile, route, inputs, user, project) for case, profile, route in CASES]
    checks = {case['job_id']: qualification_failures(case) for case in cases}
    summary = dict(root=str(root), cases=cases, checkpoint_unchanged=sha(CHECKPOINT.read_bytes()) == CHECKPOINT_PIN,
        controller_cgroup=cgroup, image_sha256=IMAGE_PIN, controller=witness(), qualification_failures=checks)
    publish(root / 'summary.json', summary)
    print(json.dumps(summary, sort_keys=True))
    if any(checks.values()) or not summary['checkpoint_unchanged']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
