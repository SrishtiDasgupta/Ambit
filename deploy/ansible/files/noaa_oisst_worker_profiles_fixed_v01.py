"""Run the fixed NOAA policy and mount qualification once on White Lion."""

import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import socket
import subprocess
import sys
import time
from types import ModuleType


BASE = Path('/nfshome/user_srishti')
RETAINED = BASE / 'ambit-oisst-20261120t205347z'
DEPENDENCIES = RETAINED / 'venv/lib/python3.10/site-packages'
MISSING = frozenset({'2023-05-03', '2023-05-07'})
CASES = (('A', 'direct'), ('B', 'staged'), ('C', 'staged'), ('D', 'direct'))
NODES = tuple(f'white-lion-node{node}' for node in range(4, 8))
APPTAINER = '/usr/bin/apptainer'
IMAGE = '/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif'


def digest(path):
    with path.open('rb') as stream:
        value = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def freeze_file(path, content):
    with path.open('xb') as stream:
        stream.write(content)
        os.fchmod(stream.fileno(), 0o444)


def publish(path, value):
    freeze_file(path, (json.dumps(value, indent=2, sort_keys=True) + '\n').encode())


def command(args, cwd, timeout=330):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return dict(argv=args, rc=result.returncode, stdout=result.stdout, stderr=result.stderr)


def fresh_case(root, name, manifest, workload):
    case = root / name
    project, staged, scratch, output = (case / 'project', case / 'view/job-inputs', case / 'scratch', case / 'work')
    for directory in (project, staged, scratch, output):
        directory.mkdir(parents=True)
    freeze_file(project / 'visibility-witness', b'approved NOAA cache\n')
    freeze_file(staged / 'stage-marker', b'job-staged\n')
    cached = {}
    entries = workload['read_manifest'](manifest)
    for day, expected in entries:
        if day.isoformat() in MISSING:
            continue
        name = workload['input_name'](day)
        content = (RETAINED / 'inputs' / name).read_bytes()
        workload['require_digest'](content, expected, day)
        freeze_file(project / name, content)
        cached[day.isoformat()] = expected
    if len(entries) != 8 or len(cached) != 6:
        raise ValueError('the common starting fixture must have eight dates and six cached objects')
    publish(case / 'initial.json', dict(verified=cached, missing=sorted(MISSING), manifest_sha256=digest(manifest)))
    return case, project, staged, scratch, output


def prepare(workload, manifest, project, staged, route, sources=None, deadline=None):
    entries = [(day, pin) for day, pin in workload['read_manifest'](manifest)
               if route == 'staged' or (sources is not None and sources[day.isoformat()] == 'staged')]
    needs_archive = any(day.isoformat() in MISSING for day, _ in entries)
    names = {row[4][0] for row in socket.getaddrinfo('www.ncei.noaa.gov', 443, type=socket.SOCK_STREAM)} if needs_archive else set()
    start = workload['process_witness']()
    inputs = []
    for day, expected in entries:
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError('trial deadline expired during preparation')
        name = workload['input_name'](day)
        source = project / name
        cached = day.isoformat() not in MISSING
        content = source.read_bytes() if cached else workload['download'](day)
        workload['require_digest'](content, expected, day)
        freeze_file(staged / name, content)
        inputs.append(dict(date=day.isoformat(), origin='project' if cached else 'archive',
                           bytes=len(content), sha256=expected))
    return dict(begin=start, end=workload['process_witness'](), inputs=inputs, address_candidates=sorted(names),
                project_path=str(project), staged_path=str(staged))


def launch(case, project, staged, scratch, output, cell, route, site, contract, sources=None, deadline=None,
           run_submission=None):
    mode = site.flexcluster_egress_mode(cell)
    binds = (*site.approved_mounts(cell, staged, project, site_policy=site.FLEXCLUSTER_EGRESS_REVISION),
             f'{contract}:/contract:ro', f'{DEPENDENCIES}:/dependencies:ro', f'{output}:/work:rw',
             f'{scratch}:/scratch:rw')
    if sources is not None:
        plan = case / 'input-plan.json'
        publish(plan, sources)
        binds += (f'{plan}:/input-plan.json:ro',)
    runtime = [APPTAINER, 'exec', '--contain', '--cleanenv', '--no-eval', '--no-home',
               '--no-mount', 'home,cwd,hostfs,bind-paths', '--pwd', '/work']
    for bind in binds:
        runtime.extend(('--bind', bind))
    argv = [*runtime, IMAGE, '/usr/bin/python3', '-I', '-B', '/contract/worker.py', cell, route, str(project)]
    if sources is not None:
        argv.append(os.path.relpath(project, staged))
    # Apptainer cleans the environment. The site hook supplies policy/proxy
    # variables, and the shim forwards only the Slurm metadata the worker needs.
    shim = '''set -eu
for key in APPTAINER_BIND APPTAINER_BINDPATH APPTAINER_MOUNT SINGULARITY_BIND SINGULARITY_BINDPATH SINGULARITY_MOUNT; do
  [[ ! -v $key ]] || exit 72
done
for key in SLURM_PROCID SLURM_NTASKS SLURM_JOB_ID SLURM_STEP_ID SLURMD_NODENAME; do
  export "APPTAINERENV_$key=${!key}"
done
exec "$@"
'''
    step = [site.FLEXCLUSTER_SRUN, mode, '--nodes=4', '--ntasks=8', '--ntasks-per-node=2',
            '--cpus-per-task=1', '--cpu-bind=cores', '--', '/usr/bin/bash', '-c', shim, 'ambit-noaa-rank', *argv]
    batch = case / 'profile.sbatch'
    freeze_file(batch, ('#!/usr/bin/bash\nset -eu\nexec ' + shlex.join(step) + '\n').encode())
    submission = ['/usr/bin/sbatch', '--parsable', '--wait', '--export=NIL', '--nodes=4', '--ntasks=8',
                  '--ntasks-per-node=2', '--cpus-per-task=1', '--mem=1024M', '--time=00:05:00',
                  f'--nodelist={",".join(NODES)}', f'--job-name=ambit-noaa-{cell}', f'--chdir={output}',
                  f'--output={output}/slurm.stdout', f'--error={output}/slurm.stderr', str(batch)]
    publish(case / 'launch.json', dict(profile=cell, route=route, mode=mode, policy=site.FLEXCLUSTER_EGRESS_REVISION,
                                     binds=binds, step=step, worker=argv, sbatch=submission))
    timeout = 330 if deadline is None else min(330, deadline - time.monotonic())
    if timeout <= 0:
        raise ValueError('trial deadline expired before submission')
    publish(case / 'submit-intent.json', {'argv': submission})
    if run_submission is not None:
        return run_submission(submission, case, timeout=timeout)
    return command(submission, case) if deadline is None else command(submission, case, timeout=timeout)


def execute_case(case, project, staged, scratch, output, cell, route, manifest, reference, workload, site, sources=None,
                 deadline=None):
    start = time.monotonic_ns()
    prep = prepare(workload, manifest, project, staged, route, sources, deadline)
    publish(case / 'preparation.json', prep)
    submitted = launch(case, project, staged, scratch, output, cell, route, site, manifest.parent, sources, deadline)
    end = time.monotonic_ns()
    publish(case / 'submission.json', submitted)
    job_id = None
    if match := re.fullmatch(r'(\d+)(?:;[^\n]+)?\s*', submitted['stdout']):
        job_id = match[1]
    receipt = dict(profile=cell, route=route, job_id=job_id, submission=submitted, preparation=prep,
                   total_seconds=(end - start) / 1e9, launch=json.loads((case / 'launch.json').read_bytes()))
    receipt['workers'] = [json.loads(path.read_bytes()) for path in sorted(output.glob('worker-*.json'))]
    receipt['access_checks'] = [json.loads(path.read_bytes()) for path in sorted(output.glob('view-*.json'))]
    receipt['diagnostics'] = {path.name: path.read_bytes()[-8192:].decode(errors='replace')
                              for path in output.glob('slurm.*')}
    if job_id is not None:
        receipt['accounting'] = command(['/usr/bin/sacct', '-j', job_id, '-n', '-P', '-o',
                                         'JobIDRaw,State,ExitCode,NTasks,NodeList'], case)
    try:
        if submitted['rc'] != 0 or job_id is None:
            raise ValueError('Slurm submission or execution failed')
        verdict = workload['validate'](manifest, reference, output, route, 8, expected_hosts=4, expected_job=job_id)
        publish(output / 'validation.json', verdict)
        receipt['scientific_verdict'] = verdict
        if sorted(view['rank'] for view in receipt['access_checks']) != list(range(8)):
            raise ValueError('missing scientific worker access check')
        if sources is not None and {day: source for worker in receipt['workers']
                                    for day, source in worker['input_sources'].items()} != sources:
            raise ValueError('worker input source receipts disagree with the submitted plan')
    except ValueError as error:
        receipt['error'] = str(error)
    publish(case / 'result.json', receipt)
    return receipt


def run_case(root, cell, route, manifest, reference, workload, site, sources=None):
    paths = fresh_case(root, cell, manifest, workload)
    return execute_case(*paths, cell, route, manifest, reference, workload, site, sources)


def agent_block(root, manifest, reference, workload, site, data, agent, controller):
    frozen = data['campaign']
    source_pins = frozen['source_sha256']
    if (frozen['qualification']['validated'] is not True or frozen['blocks'] != agent['blocks']()
            or frozen['model'] != controller['MODEL'] or frozen['trial_seconds'] != agent['TRIAL_SECONDS']
            or frozen['fixture_pins'] != data['fixture_pins'] or frozen['deployment_pins'] != data['deployment_pins']
            or source_pins != {name: hashlib.sha256(text.encode()).hexdigest() for name, text in data['sources'].items()}):
        raise ValueError('live agent campaign disagrees with the frozen plan')
    [block] = [row for row in frozen['blocks'] if row['label'] == root.name]
    publish(root / 'campaign-plan.json', frozen)
    key = controller['_key'](BASE / '.config/ambit/blablador.key')
    dates = tuple(day.isoformat() for day, _ in workload['read_manifest'](manifest))
    all_attempts, trials, stop_reason = [], [], None
    for trial in block['order']:
        cell, name = trial['profile'], trial['trial']
        case, project, _, _, _ = fresh_case(root, name, manifest, workload)
        journal_dir = case / 'journal'
        journal_dir.mkdir()
        journal = controller['Journal'](journal_dir, workload['process_witness'])
        selected = site.WORKER_EXECUTION_PROFILES[cell]
        facts = agent['environment'](dates, set(dates) - MISSING, selected.shared_project, selected.external_service)
        publish(case / 'environment.json', facts)
        began = time.monotonic()
        deadline = began + frozen['trial_seconds']
        start_index = len(all_attempts)
        attempt_count = 0
        journal.record('trial-start', trial=name, profile=cell)

        def choose(history, remaining):
            return controller['model_action'](history, dates, journal, key, remaining,
                request_body=agent['request'](frozen['model'], facts, history))

        def dispatch(action):
            nonlocal attempt_count
            if action['action'] == 'inspect_inputs':
                return {'state': 'input-availability', 'inputs': facts['inputs']}
            sources = action['inputs']
            if refused := agent['refused'](sources, facts):
                return {'state': 'profile-refused', 'inputs': refused}
            attempt_count += 1
            attempt = case / f'attempt-{attempt_count:03d}'
            staged, scratch, output = attempt / 'view/job-inputs', attempt / 'scratch', attempt / 'work'
            for directory in (staged, scratch, output):
                directory.mkdir(parents=True)
            freeze_file(staged / 'stage-marker', b'job-staged\n')
            publish(attempt / 'requested-sources.json', sources)
            try:
                row = execute_case(attempt, project, staged, scratch, output, cell, 'mixed', manifest,
                                   reference, workload, site, sources, deadline)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                state = 'scheduler-uncertain' if (attempt / 'submit-intent.json').exists() else 'tool-failed'
                result = dict(state=state, detail=type(error).__name__, attempt=attempt_count)
                publish(attempt / 'failure.json', result)
                return result
            row.update(trial=name, attempt=attempt_count, requested_sources=sources)
            all_attempts.append(row)
            if 'error' not in row:
                return dict(state='scientific-pass', job_id=row['job_id'], attempt=attempt_count,
                            scientific_result=row['scientific_verdict']['days'])
            accounting = row.get('accounting', {}).get('stdout', '')
            terminal = any(line.split('|')[:2] in ([row['job_id'], state] for state in controller['TERMINAL_SLURM'])
                           for line in accounting.splitlines())
            if not terminal:
                return dict(state='scheduler-uncertain', job_id=row['job_id'], attempt=attempt_count)
            if (any('error' in worker for worker in row['access_checks'])
                    or 'was not applied' in row['diagnostics'].get('slurm.stderr', '')):
                return dict(state='scheduler-uncertain', reason='worker-policy-or-mount-check-failed', job_id=row['job_id'])
            return dict(state='scientific-failed', job_id=row['job_id'], attempt=attempt_count, reason=row['error'])

        outcome = controller['run_turns'](choose, dispatch, dates, journal, deadline=deadline, validator=agent['action'])
        ended = time.monotonic()
        journal.record('trial-end', trial=name, profile=cell, outcome=outcome)
        events = [json.loads(path.read_bytes()) for path in sorted(journal_dir.glob('*.json'))]
        summary = dict(trial=name, profile=cell, outcome=outcome, total_seconds=ended - began,
                       model_calls=sum(event['kind'] == 'provider-request' for event in events),
                       rejections=sum(event['kind'] == 'rejected' for event in events),
                       refused=sum(event['kind'] == 'result' and event['result']['state'] == 'profile-refused'
                                   for event in events),
                       submissions=sum((case / f'attempt-{n:03d}/submit-intent.json').exists()
                                       for n in range(1, attempt_count + 1)),
                       tool_attempts=attempt_count,
                       jobs=[row['job_id'] for row in all_attempts[start_index:] if row['job_id'] is not None],
                       journal_pins={path.name: digest(path) for path in journal_dir.glob('*.json')})
        publish(case / 'summary.json', summary)
        trials.append(summary)
        if (outcome['state'] == 'scheduler-uncertain' or (outcome['state'] == 'controller-failed'
                and any(code in outcome.get('reason', '') for code in ('HTTP 401', 'HTTP 403', 'pinned model')))):
            stop_reason = outcome
            break
    return dict(root=str(root), trials=trials, cases=all_attempts, planned_trials=block['order'],
                stop_reason=stop_reason, all_passed=len(trials) == len(block['order']) and stop_reason is None)


def main():
    label = sys.argv[1]
    if os.uname().nodename != 'white-lion-login' or not re.fullmatch(r'ambit-worker-profiles-[a-z0-9-]{1,20}', label):
        raise ValueError('unexpected fixed qualification host or run ID')
    if os.geteuid() == 0:
        raise ValueError('scientific preparation must run as the study account')
    data = json.load(sys.stdin)
    for path, pin in data['deployment_pins'].items():
        if digest(Path(path)) != pin:
            raise ValueError(f'live deployment pin changed for {path}')
    for key in tuple(os.environ):
        if key.lower().endswith('_proxy'):
            del os.environ[key]
    root = BASE / label
    root.mkdir(mode=0o700)
    contract = root / 'contract'
    contract.mkdir()
    for name, source in data['sources'].items():
        freeze_file(contract / name, source.encode())
    manifest, reference = (contract / name for name in ('manifest.json', 'reference.json'))
    for path in (manifest, reference):
        freeze_file(path, (RETAINED / 'frozen' / path.name).read_bytes())
        if digest(path) != data['fixture_pins'][path.name]:
            raise ValueError(f'retained fixture pin changed for {path.name}')
    workload = runpy.run_path(str(contract / 'workflow.py'))
    site = ModuleType('ambit_noaa_mount_profile')
    sys.modules[site.__name__] = site
    exec(compile(data['sources']['profile.py'], str(contract / 'profile.py'), 'exec'), site.__dict__)
    if data.get('study_mode') == 'agent':
        agent = runpy.run_path(str(contract / 'agent.py'))
        controller = runpy.run_path(str(contract / 'controller.py'))
        report = agent_block(root, manifest, reference, workload, site, data, agent, controller)
        publish(root / 'fixed-summary.json', report)
        print(json.dumps(report, sort_keys=True))
        if not report['all_passed']:
            raise SystemExit(1)
        return
    planned = (('B', 'mixed'),) if data.get('study_mode') == 'mixed-qualification' else CASES
    publish(root / 'plan.json', dict(cases=planned, fixture=data['fixture_pins'], runtime=data['deployment_pins'],
                                     contract_pins={file.name: digest(file) for file in contract.iterdir()}))
    cases = []
    for cell, route in planned:
        sources = ({day.isoformat(): 'staged' if day.isoformat() in MISSING else 'project'
                    for day, _ in workload['read_manifest'](manifest)} if route == 'mixed' else None)
        row = run_case(root, cell, route, manifest, reference, workload, site, sources)
        cases.append(row)
        if 'error' in row:
            break
    report = dict(root=str(root), cases=cases, all_passed=len(cases) == len(planned) and 'error' not in cases[-1])
    publish(root / 'fixed-summary.json', report)
    print(json.dumps(report, sort_keys=True))
    if not report['all_passed']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
