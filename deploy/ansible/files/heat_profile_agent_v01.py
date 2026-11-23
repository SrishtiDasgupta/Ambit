"""Dispatch the frozen heat comparison on the trusted submission host."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
import tarfile
import time
from types import ModuleType


def load(name: str, source: str) -> ModuleType:
    module = ModuleType(name)
    sys.modules[name] = module
    exec(compile(source, name, 'exec'), module.__dict__)
    return module


def controller_witness() -> dict | None:
    try:
        boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        return dict(boot_id=boot, host=os.uname().nodename, pid=os.getpid(),
                    boot_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME))
    except (OSError, AttributeError):
        return None


def reconcile(row: dict, started: str, user: str) -> dict:
    """Preserve queries by the unique submitted name and never resubmit blindly."""
    name = next(arg.split('=', 1)[1] for arg in row['launch']['sbatch'] if arg.startswith('--job-name='))
    results = []
    for argv in (['/usr/bin/squeue', '--noheader', '--user', user, '--name', name, '--format=%i|%j|%T'],
                 ['/usr/bin/sacct', '-X', '-n', '-P', '--user', user, '--name', name, '-S', started,
                  '-o', 'JobIDRaw,JobName,State']):
        try:
            result = subprocess.run(argv, capture_output=True, text=True, timeout=20, env={**os.environ, 'TZ': 'UTC'})
            results.append(dict(argv=argv, rc=result.returncode, stdout=result.stdout, stderr=result.stderr))
        except subprocess.TimeoutExpired:
            results.append(dict(argv=argv, error='reconciliation query timed out'))
    matches = {pieces[0] for result in results if result.get('rc') == 0
               for line in result['stdout'].splitlines() if len(pieces := line.split('|')) == 3
               and pieces[1] == name and pieces[0].isdigit()}
    return dict(queries=results, candidate_job_ids=sorted(matches),
                state='job-found' if len(matches) == 1 else 'submission-uncertain')


def capture_input_objects(row: dict, directory: Path, driver: ModuleType) -> dict:
    result = {}
    for role, path in (('project', directory / 'project/seed.petsc'),
                       ('staged', directory / 'view/job-inputs/seed.petsc')):
        if path.is_file():
            info = path.stat()
            result[role] = dict(path=str(path), bytes=info.st_size, inode=info.st_ino, sha256=driver.digest(path))
    return result


def project_seed(row: dict, private: Path, checker: ModuleType) -> dict:
    raw = Path(row['work']) / 'solution.petsc'
    derived = private / f"{row['artifact']}-dirichlet.petsc"
    began = time.monotonic()
    receipt = checker.project_boundary(raw, derived, 65)
    residual, error = checker.relative_metrics(checker.read_field(derived, 65), 65)
    verdict = row['verdict']
    if (receipt['source_sha256'] != verdict['artifact_sha256'] or residual > checker.RESIDUAL_LIMIT
            or error != verdict['relative_solution_error'] or receipt['artifact_bytes'] != 33808):
        raise ValueError('the derived seed failed its independent check')
    return dict(grid=65, job_id=row['job_id'], artifact=row['artifact'], path=str(derived), bytes=33808,
                sha256=receipt['artifact_sha256'], raw_coarse_sha256=receipt['source_sha256'],
                relative_residual=residual, relative_solution_error=error,
                boundary_projection=receipt, seconds=time.monotonic()-began)


def inspect(row: dict, checker: ModuleType) -> dict:
    output = dict(state='completed-attempt', attempt=row['attempt'], job_id=row['job_id'], grid=row['grid'],
                  start=row['requested_start'], artifact=row.get('artifact'), solver_output=row.get('stdout_tail', '')[-1800:])
    if 'failure' in row:
        output['failure'] = row['failure']
    if verdict := row.get('verdict'):
        output.update({name: verdict[name] for name in ('converged', 'accurate', 'passed', 'relative_residual',
                                                        'relative_solution_error', 'solver')})
        output['eligible_seed'] = bool(row.get('seed_offer'))
        n = row['grid']
        values = checker.read_field(Path(row['work']) / 'solution.petsc', n)
        output['computed_centerline_samples'] = [[j/(n-1), values[j*n + n//2]] for j in range(0, n, (n-1)//8)]
    return output


def run_trial(context: tuple, trial: dict, modules: dict, key: str, journal_dir: Path) -> tuple[dict, list[dict]]:
    driver, checker = modules['driver.py'], modules['checker.py']
    agent, provider = modules['agent.py'], modules['provider.py']
    root, contract, plan_path, profiles, _, scope, user = context
    name, profile = trial['trial'], trial['profile']
    private = journal_dir.parent
    journal_dir.mkdir(0o700)
    began = time.monotonic()
    deadline = began + agent.TRIAL_SECONDS
    initial_executor = driver.EXECUTOR
    initial_wait = driver.wait_for_job
    driver.EXECUTOR = initial_executor.replace("with Path(data['submission_path']).open('x') as stream:",
        f"if time.monotonic() >= {deadline!r}:\n    raise SystemExit('action deadline elapsed before sbatch')\n"
        "with Path(data['submission_path']).open('x') as stream:")
    if driver.EXECUTOR == initial_executor:
        raise ValueError('could not bind the qualified launch to the action deadline')
    journal = provider.Journal(journal_dir, controller_witness)
    journal.record('trial-start', trial=name, profile=profile, trial_seconds=agent.TRIAL_SECONDS)
    attempts, artifacts, seeds = {}, {}, {}

    def wait_for_terminal(job: str) -> list[dict]:
        while time.monotonic() < deadline + 45:
            rows = driver.accounting(job)
            if any(row['JobIDRaw'] == job and row['State'].split()[0] in driver.TERMINAL for row in rows):
                return rows
            time.sleep(1)
        raise TimeoutError(f'Slurm job {job} remains active after the trial action deadline and accounting grace')

    driver.wait_for_job = wait_for_terminal

    def choose(history: list[dict], remaining: float) -> object:
        return provider.model_action(history, (), journal, key, remaining, request_body=agent.request(profile, history))

    def dispatch(value: dict) -> dict:
        mode = value['action']
        if mode == 'inspect':
            selected = artifacts.get(value['artifact']) if 'artifact' in value else attempts.get(value['attempt'])
            return inspect(selected, checker) if selected else dict(state='refused', reason='Unknown ID in this trial.')
        if mode == 'return':
            selected = artifacts.get(value['artifact'])
            if selected is None:
                return dict(state='refused', reason='Return a completed field produced in this trial.')
            seed = selected.get('seed')
            seed_path = None
            if seed:
                chosen = selected['input_objects']['project' if selected['route'] == 'direct' else 'staged']
                seed_path = Path(chosen['path'])
                if driver.digest(seed_path) != seed['sha256']:
                    return dict(state='scientific-pass', verdict='failed_immutability', artifact=value['artifact'])
            began_check = time.monotonic()
            try:
                verdict = checker.verify(Path(selected['work']), plan_path, selected['job_id'], selected['grid'],
                                         seed_path, seed['grid'] if seed else None)
                valid = verdict['artifact_sha256'] == selected['verdict']['artifact_sha256'] and verdict['passed']
                return dict(state='scientific-pass', verdict='pass' if valid else 'fail', artifact=value['artifact'],
                            final_check=verdict, final_check_seconds=time.monotonic()-began_check)
            except (OSError, ValueError) as error:
                return dict(state='scientific-pass', verdict='checker-failed', reason=str(error), artifact=value['artifact'],
                            final_check_seconds=time.monotonic()-began_check)
        refusal = agent.source_refusal(value, profile, set(seeds))
        if refusal:
            return dict(state='refused', reason=refusal)
        if time.monotonic() >= deadline:
            return dict(state='refused', reason='Action deadline elapsed before preparation.')
        number = len(attempts) + 1
        attempt = f'attempt-{number:03d}'
        case = f"{root.parent.name[-2:]}-{name}-a{number:03d}"
        route = 'cold' if value['start'] == 'zero' else value['start']
        seed = seeds.get(value.get('artifact'))
        started = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(time.time()-3))
        journal.record('attempt-start', attempt=attempt, case=case, request=value)
        try:
            row = driver.run_case(context, case, profile, route, value['grid'], seed)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            intent = root / case / 'intent.json'
            row = json.loads(intent.read_bytes()) if intent.exists() else dict(case=case, job_id=None, profile=profile,
                                                                             grid=value['grid'], route=route, seed=seed)
            row.update(failure=str(error), stop=intent.exists())
        row.update(trial=name, attempt=attempt, requested_start=value['start'], selected_seed=value.get('artifact'),
                   input_objects=capture_input_objects(row, root / case, driver))
        attempts[attempt] = row
        if row.get('stop'):
            if row.get('launch'):
                row['reconciliation'] = reconcile(row, started, user.pw_name)
                if row['job_id'] is None and row['reconciliation']['state'] == 'job-found':
                    [row['job_id']] = row['reconciliation']['candidate_job_ids']
                if row['job_id'] and not row.get('accounting'):
                    try:
                        row['accounting'] = initial_wait(row['job_id'])
                    except (TimeoutError, subprocess.SubprocessError) as error:
                        row['reconciliation']['terminal_wait_error'] = str(error)
            driver.save(private / f'{attempt}.json', row)
            return dict(state='scheduler-uncertain', reason=row['failure'], attempt=attempt, job_id=row['job_id'])
        if row.get('verdict'):
            artifact = row['artifact'] = f'field-{number:03d}'
            artifacts[artifact] = row
            if row['grid'] == 65 and row['verdict']['converged']:
                try:
                    seeds[artifact] = row['seed_offer'] = project_seed(row, private, checker)
                except (OSError, ValueError) as error:
                    row['seed_failure'] = str(error)
        driver.save(private / f'{attempt}.json', row)
        return inspect(row, checker)

    try:
        outcome = provider.run_turns(choose, dispatch, (), journal, deadline=deadline, validator=agent.action)
    finally:
        driver.EXECUTOR = initial_executor
        driver.wait_for_job = initial_wait
    if outcome['state'] == 'scientific-pass':
        outcome['state'] = 'final-artifact-accepted' if outcome['verdict'] == 'pass' else 'final-artifact-rejected'
    elif outcome['state'] == 'controller-failed':
        outcome['state'] = 'provider-failed'
    elapsed = time.monotonic()-began
    journal.record('trial-end', trial=name, profile=profile, outcome=outcome, elapsed_seconds=elapsed)
    events = [json.loads(path.read_bytes()) for path in sorted(journal_dir.glob('*.json'))]
    return dict(**trial, outcome=outcome, elapsed_seconds=elapsed, tool_attempts=len(attempts),
                model_calls=sum(event['kind'] == 'provider-request' for event in events),
                malformed=sum(event['kind'] == 'rejected' for event in events),
                refusals=sum(event['kind'] == 'result' and event['result']['state'] == 'refused' for event in events),
                journal_pins={str(path.relative_to(root.parent)): driver.digest(path) for path in journal_dir.glob('*.json')}), list(attempts.values())


def model_key(driver: ModuleType, provider_source: str, user: pwd.struct_passwd) -> str:
    source = ("import sys,types; from pathlib import Path; module=types.ModuleType('trusted_heat_key'); "
              "sys.modules[module.__name__]=module; "
              "exec(compile(sys.stdin.read(), 'trusted_heat_key', 'exec'), vars(module)); "
              "print(module._key(Path(sys.argv[1])))")
    key = subprocess.run(['/usr/bin/setpriv', f'--reuid={user.pw_uid}', f'--regid={user.pw_gid}',
                          '--init-groups', '--reset-env', '--', '/usr/bin/python3.10', '-I', '-S', '-B', '-c', source,
                          str(driver.BASE / '.config/ambit/blablador.key')], input=provider_source,
                         capture_output=True, text=True, timeout=15, cwd='/')
    if key.returncode or not key.stdout.strip():
        raise ValueError('the pinned provider credential is unavailable to the study account')
    return key.stdout.strip()


def archive(root: Path, private: Path, driver: ModuleType) -> dict:
    path = private / 'scientific-artifacts.tar.gz'
    pins = {}
    with path.open('xb') as output, tarfile.open(fileobj=output, mode='w:gz', compresslevel=1, dereference=True) as bundle:
        for member in sorted(root.rglob('*')):
            if member.is_symlink():
                raise ValueError('unexpected symlink in heat agent evidence')
            if member.is_file() and member != path:
                relative = str(member.relative_to(root))
                pins[relative] = driver.digest(member)
                bundle.add(member, arcname=relative, recursive=False)
    return dict(path=str(path), sha256=driver.digest(path), files=pins)


def main() -> None:
    if os.geteuid() != 0 or os.uname().nodename != 'white-lion-login':
        raise ValueError('heat campaign must run on the White Lion submission host')
    data = json.load(sys.stdin)
    plan, sources, scope = data['plan'], data['sources'], data['scope']
    if {name: sha256(source.encode()).hexdigest() for name, source in sources.items()} != plan['source_pins']:
        raise ValueError('heat campaign sources disagree with the frozen plan')
    modules = {name: load(f'heat_campaign_{name[:-3]}', source) for name, source in sources.items()
               if name in ('driver.py', 'checker.py', 'profile.py', 'provider.py', 'agent.py')}
    driver, checker, profile, agent, provider = (modules[name+'.py'] for name in ('driver','checker','profile','agent','provider'))
    if (plan['blocks'] != agent.blocks() or plan['provider']['settings'] != agent.SETTINGS or provider.MODEL != agent.MODEL
            or plan['provider']['host'] != provider.PROVIDER or plan['provider']['route'] != provider.API_ROUTE
            or plan['trial_seconds'] != agent.TRIAL_SECONDS or checker.CONTRACT != plan['numerical_contract']
            or scope != '/sys/fs/cgroup/ambit-noaa-obs-stage-20261122-heat-fs-ag-v01'):
        raise ValueError('heat campaign or capture scope disagrees with its frozen protocol')
    [block] = [item for item in plan['blocks'] if item['label'] == data['block']]
    driver.BUILD = driver.BASE / 'ambit-heat-v01-link/output'
    for path, digest in {**plan['runtime_pins'], driver.BUILD / 'heat': plan['binary_sha256'],
                         driver.BUILD / 'libopenblas.so.0': plan['openblas_sha256']}.items():
        if driver.digest(path) != digest:
            raise ValueError(f'qualified heat runtime pin changed: {path}')
    user = pwd.getpwnam('user_srishti')
    key = model_key(driver, sources['provider.py'], user)
    root = driver.BASE / block['label']
    root.mkdir(0o755)
    contract, private = root / 'contract', root / 'private'
    contract.mkdir(0o755)
    private.mkdir(0o700)
    plan_path = private / 'plan.json'
    driver.save(plan_path, plan)
    for name, source in sources.items():
        driver.put((contract if name in ('worker.py', 'mount_probe.py', 'petsc.options') else private) / name, source.encode())
    trials, cases, stop = [], [], None
    for trial in block['order']:
        name = trial['trial']
        if stop:
            trials.append(dict(**trial, outcome=dict(state='not-started', reason=stop)))
            continue
        trial_root, trial_private = root / name, private / name
        trial_root.mkdir(0o755)
        trial_private.mkdir(0o700)
        context = trial_root, contract, plan_path, profile, vars(checker), scope, user
        summary, rows = run_trial(context, trial, modules, key, trial_private / 'journal')
        trials.append(summary)
        cases.extend(rows)
        driver.save(trial_private / 'trial.json', summary)
        if summary['outcome']['state'] == 'scheduler-uncertain':
            stop = 'uncertain scheduler evidence requires reconciliation'
        if summary['outcome']['state'] == 'provider-failed' and 'pinned model' in summary['outcome']['reason']:
            stop = 'model identity changed'
    receipt = dict(block=block, trials=trials, cases=cases, stop=stop)
    driver.save(private / 'block.json', receipt)
    print(json.dumps(dict(**receipt, archive=archive(root, private, driver)), sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
