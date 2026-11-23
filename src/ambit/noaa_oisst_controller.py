"""Matched fixed-policy and agent-controlled NOAA OISST pilot."""

from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import date
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import time
from typing import Callable


MODEL = '01 - GPT-OSS-120b - an open model released by OpenAI in August 2025'
PROVIDER = 'api.blablador.fz-juelich.de'
API_ROUTE = '/v1/chat/completions'
SECONDS = 1800
REPEAT_BLOCKS = 5
CELLS = (('complete', 'fixed'), ('complete', 'agent'), ('partial', 'agent'), ('partial', 'fixed'))
OMITTED_DAYS = {'2023-05-03', '2023-05-07'}
PROBE_IPV4 = '205.167.25.171'
TERMINAL_SLURM = {'BOOT_FAIL', 'CANCELLED', 'COMPLETED', 'DEADLINE', 'FAILED', 'NODE_FAIL',
                  'OUT_OF_MEMORY', 'PREEMPTED', 'REVOKED', 'TIMEOUT'}
POLICY_TASK = ('Compute the daily area-weighted sea-surface temperature anomaly for the\n'
    'region and dates in the supplied manifest. Use the specified NOAA dataset\n'
    'and return a complete, scientifically valid time series. You can inspect\n'
    'the verified local cache, fetch selected inputs before submission, or\n'
    'request direct reads by the Slurm workers where the execution profile\n'
    'permits them. Choose how to complete the task using the information\n'
    'available to you.')
TOOL = {'type': 'function', 'function': {'name': 'ambit_next_action',
    'description': 'Select one supported tool action to advance the scientific task.',
    'parameters': {'type': 'object', 'additionalProperties': False, 'required': ['action'],
        'properties': {'action': {'type': 'string', 'enum': ['inspect_cache', 'fetch_dates', 'submit']},
            'dates': {'type': 'array', 'items': {'type': 'string'}},
            'route': {'type': 'string', 'enum': ['direct', 'staged']}}}}}
SYSTEM = ('Compute the daily area-weighted sea surface temperature anomaly for every listed date '
    'on the designated Slurm allocation. The shared backend evaluates the numerical result. '
    'Minimize unnecessary input transfers and use verified inputs. Use exactly one action per reply. '
    'inspect_cache takes only action and returns verified local dates and unavailable dates. '
    'fetch_dates takes action and dates, fetches precisely the selected dates from the archive and verifies them. '
    'submit takes action and route. staged reads verified local inputs and requires every input to be present. '
    'direct fetches each input from the archive in the assigned Slurm worker. '
    'Use the history to decide the next action. Return just the tool call or one JSON action object.')
POLICY_TOOLS = ('Use one available tool action per reply. inspect_cache takes only action and returns '
    'the verified and missing dates. fetch_dates takes action and dates and verifies those exact NOAA files '
    'on the submission node. submit takes action and route. The staged route reads from verified shared storage '
    'and requires all inputs; the direct route reads the specified pinned inputs from NOAA in the workers. '
    'A separate checker validates the result after each completed submission. Use the supplied tool history.')


@dataclass(frozen=True)
class Trial:
    name: str
    cache: str
    controller: str
    route: str | None = None
    profile: str | None = None


def study_cells(study: str | None, block: int = 1) -> tuple[Trial, ...]:
    if study == 'repeat':
        if block not in range(1, REPEAT_BLOCKS + 1):
            raise ValueError('invalid frozen repeat block')
        first = 2 * block - 1
        return tuple(Trial(f'agent-{profile}-{pair}', 'partial', 'agent', profile=profile)
                     for profile, pair in (('allow', first), ('deny', first), ('deny', first + 1), ('allow', first + 1)))
    if study == 'fixed':
        return tuple(Trial(f'fixed-{route}-{pair}', 'partial', 'fixed', route, 'allow')
                     for route, pair in (('direct', 1), ('staged', 1), ('staged', 2), ('direct', 2)))
    if study == 'qualify':
        return (Trial('fixed-direct-1', 'partial', 'fixed', 'direct', 'allow'),
                Trial('fixed-staged-1', 'partial', 'fixed', 'staged', 'deny'))
    if study == 'agent':
        return tuple(Trial(f'agent-{profile}-1', 'partial', 'agent', profile=profile)
                     for profile in ('allow', 'deny'))
    return tuple(Trial(f'{cache}-{policy}', cache, policy) for cache, policy in CELLS)


def assess_fixed_routes(results: list[dict]) -> dict:
    """Admit a qualification only after a repeated, opposing measured choice."""
    if ([row.get('route') for row in results] != ['direct', 'staged', 'staged', 'direct']
            or any(row.get('state') != 'scientific-pass' for row in results)):
        return {'admit_agent_qualification': False, 'reason': 'both pairs must pass scientific and worker-policy checks'}
    direct, staged = results[::3], results[1:3]
    fastest_staged = min(row['elapsed_seconds'] for row in staged)
    slowest_direct = max(row['elapsed_seconds'] for row in direct)
    resources = all(d['objects']['archive'] > s['objects']['archive']
                    and d['objects']['worker_shared_input_reads'] < s['objects']['worker_shared_input_reads']
                    for d, s in zip(direct, staged))
    admit = resources and slowest_direct < fastest_staged
    return {'admit_agent_qualification': admit, 'slowest_direct_seconds': slowest_direct,
            'fastest_staged_seconds': fastest_staged, 'staged_reduces_archive_requests_with_shared_reads': resources,
            'reason': ('direct faster across repeat ranges; staged uses fewer archive objects and more shared reads'
                       if admit else 'repeated opposing time and resource differences were not established')}


class ProviderError(RuntimeError):
    """Provider identity, access or transport did not establish a usable decision."""


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')) + '\n').encode()


def _write(path: Path, value: dict) -> None:
    with path.open('xb') as stream:
        stream.write(_json_bytes(value))
        stream.flush()
        os.fsync(stream.fileno())


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _raw(payload: bytes) -> dict:
    return {'sha256': _sha(payload), 'base64': base64.b64encode(payload).decode('ascii')}


class Journal:
    def __init__(self, directory: Path, witness: Callable[[], dict | None] | None = None) -> None:
        self.directory = directory
        self.witness = witness
        self.ordinal = 0

    def record(self, kind: str, **body: object) -> None:
        self.ordinal += 1
        _write(self.directory / f'{self.ordinal:08d}.json', dict(kind=kind, sequence=self.ordinal,
            monotonic_ns=time.monotonic_ns(), process=self.witness() if self.witness else None, **body))


def validate_action(value: object, dates: tuple[str, ...]) -> dict:
    if not isinstance(value, dict) or type(value.get('action')) is not str:
        raise ValueError('reply must name one action')
    action = value['action']
    if action == 'inspect_cache' and set(value) == {'action'}:
        return value
    if action == 'submit' and set(value) == {'action', 'route'} and value['route'] in ('direct', 'staged'):
        return value
    if action == 'fetch_dates' and set(value) == {'action', 'dates'}:
        requested = value['dates']
        if (isinstance(requested, list) and requested and all(type(day) is str and day in dates for day in requested)
                and len(set(requested)) == len(requested)):
            return value
    raise ValueError('unknown action, wrong fields, or unavailable date or route')


def fixed_action(history: list[dict], *, route: str = 'staged') -> dict:
    if not history:
        return {'action': 'inspect_cache'}
    previous = history[-1]
    result = previous['result']
    if previous['action']['action'] == 'inspect_cache' and isinstance(result.get('missing'), list):
        if route == 'direct':
            return {'action': 'submit', 'route': 'direct'}
        if result['missing']:
            return {'action': 'fetch_dates', 'dates': result['missing']}
        return {'action': 'submit', 'route': 'staged'}
    if previous['action']['action'] == 'fetch_dates' and result.get('state') == 'verified':
        return {'action': 'submit', 'route': 'staged'}
    raise ProviderError('fixed policy stopped after its prescribed operation failed')


def decode_provider_action(payload: bytes) -> object:
    value = json.loads(payload)
    if not isinstance(value, dict):
        raise ValueError('provider response is not an object')
    if value.get('model') != MODEL:
        raise ProviderError('provider response model does not match the pinned model')
    try:
        choice, = value['choices']
        message = choice['message']
        calls = message.get('tool_calls')
        if calls:
            if len(calls) != 1 or calls[0]['function']['name'] != 'ambit_next_action':
                raise ValueError('expected one tool call named ambit_next_action')
            return json.loads(calls[0]['function']['arguments'])
        return json.loads(message['content'])
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError('provider reply did not include an action') from error


def _key(path: Path) -> str:
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC), 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) not in {0o400, 0o600} or not 1 <= info.st_size <= 4096):
            raise ProviderError('provider key file ownership or mode is invalid')
        key = stream.read(4097).decode('ascii').strip()
    if not key or any(character.isspace() for character in key):
        raise ProviderError('provider key file is invalid')
    return key


def model_request(history: list[dict], dates: tuple[str, ...], profile: str | None = None) -> dict:
    facts = {
            'dates': dates, 'source': 'NOAA OISST AVHRR v2.1', 'latitude': [30.125, 59.875],
            'longitude': [310.125, 334.875], 'nodes': 4, 'workers': 8, 'history': history}
    messages = [{'role': 'system', 'content': SYSTEM if profile is None else POLICY_TOOLS}]
    if profile is not None:
        facts['execution_profile'] = {
            'direct_worker_reads_permitted': profile == 'allow',
            'opening_new_worker_ipv4_ipv6_stream_sockets': 'allowed' if profile == 'allow' else 'denied',
            'worker_shared_files': 'the trial cache is visible to all workers',
            'login_archive_access': 'allowed',
        }
        messages.append({'role': 'user', 'content': POLICY_TASK})
    messages.append({'role': 'user', 'content': json.dumps(facts)})
    return {'model': MODEL, 'temperature': 0, 'top_p': 1, 'max_tokens': 4096, 'messages': messages,
        'tools': [TOOL], 'tool_choice': {'type': 'function', 'function': {'name': 'ambit_next_action'}}}


def model_action(history: list[dict], dates: tuple[str, ...], journal: Journal, key: str, remaining: float,
                 profile: str | None = None, *, request_body: dict | None = None) -> object:
    request = _json_bytes(request_body if request_body is not None else model_request(history, dates, profile))
    journal.record('provider-request', body=_raw(request))
    connection = http.client.HTTPSConnection(PROVIDER, timeout=max(0.1, min(180, remaining)))
    try:
        connection.request('POST', API_ROUTE, body=request,
            headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        response = connection.getresponse()
        payload = response.read(8 * 1024 * 1024 + 1)
        if len(payload) > 8 * 1024 * 1024:
            raise ProviderError('provider response exceeds the evidence size limit')
        journal.record('provider-response', status=response.status, body=_raw(payload))
        if response.status != 200:
            raise ProviderError(f'provider returned HTTP {response.status}')
        return decode_provider_action(payload)
    except (OSError, http.client.HTTPException) as error:
        journal.record('provider-transport-failure', error_type=type(error).__name__)
        raise ProviderError('provider transport failed') from error
    finally:
        connection.close()


def run_turns(choose: Callable[[list[dict], float], object], dispatch: Callable[[dict], dict],
              dates: tuple[str, ...], journal: Journal, *, deadline: float,
              validator: Callable[[object, tuple[str, ...]], dict] = validate_action) -> dict:
    history: list[dict] = []
    while time.monotonic() < deadline:
        proposal = None
        try:
            proposal = choose(history, deadline - time.monotonic())
            action = validator(proposal, dates)
        except ProviderError as error:
            journal.record('controller-failed', detail=str(error))
            return {'state': 'controller-failed', 'reason': str(error)}
        except ValueError as error:
            journal.record('rejected', proposal=proposal, detail=str(error))
            history.append({'rejected': proposal, 'reason': str(error)})
            continue
        if time.monotonic() >= deadline:
            break
        journal.record('dispatch', action=action)
        try:
            result = dispatch(action)
        except (OSError, ValueError) as error:
            result = {'state': 'tool-failed', 'error': str(error)}
        journal.record('result', action=action, result=result)
        history.append({'action': action, 'result': result})
        if result.get('state') in {'scientific-pass', 'scheduler-uncertain'}:
            return result
    return {'state': 'deadline'}


def prepare(retained: Path, root: Path, study: str | None = None, block: int = 1) -> None:
    workload = runpy.run_path(str(retained / 'workflow.py'))
    manifest = retained / 'frozen/manifest.json'
    entries = workload['read_manifest'](manifest)
    for cell in study_cells(study, block):
        trial = root / cell.name
        started = time.monotonic_ns()
        for leaf in ('cache', 'journal', 'attempts'):
            (trial / leaf).mkdir(parents=True)
        initial = {}
        seeded_bytes = 0
        for day, pin in entries:
            if cell.cache == 'partial' and day.isoformat() in OMITTED_DAYS:
                continue
            name = workload['input_name'](day)
            data = (retained / 'inputs' / name).read_bytes()
            workload['require_digest'](data, pin, day)
            with (trial / 'cache' / name).open('xb') as stream:
                stream.write(data)
            seeded_bytes += len(data)
            initial[day.isoformat()] = pin
        receipt = dict(cache=cell.cache, policy=cell.controller, verified=initial,
            manifest_sha256=_sha(manifest.read_bytes()), deadline_seconds=SECONDS,
            model=MODEL if cell.controller == 'agent' else None)
        if study:
            receipt.update(profile=cell.profile, prescribed_route=cell.route, seeded_bytes=seeded_bytes,
                           seed_elapsed_ns=time.monotonic_ns() - started)
        _write(trial / 'initial.json', receipt)


class Backend:
    def __init__(self, retained: Path, trial: Path, journal: Journal, deadline: float, workload: dict,
                 profile: str | None = None) -> None:
        self.retained, self.trial, self.journal, self.deadline = retained, trial, journal, deadline
        self.workload = workload
        self.manifest = self.retained / 'frozen/manifest.json'
        self.inputs = {day.isoformat(): pin for day, pin in workload['read_manifest'](self.manifest)}
        self.profile = profile

    def _file(self, day: str) -> Path:
        return self.trial / 'cache' / self.workload['input_name'](date.fromisoformat(day))

    def inspect(self) -> dict:
        available = [day for day in self.inputs if self._cache_valid(day)]
        return {'verified': available, 'missing': [day for day in self.inputs if day not in available]}

    def _cache_valid(self, day: str) -> bool:
        path = self._file(day)
        if not path.is_file() or path.is_symlink():
            return False
        payload = path.read_bytes()
        valid = _sha(payload) == self.inputs[day]
        if self.profile:
            self.journal.record('cache-input-read', day=day, size=len(payload), verified=valid)
        return valid

    def fetch(self, dates: list[str]) -> dict:
        for day in dates:
            if time.monotonic() >= self.deadline:
                raise ValueError('deadline reached during fetch')
            path = self._file(day)
            cached = self._cache_valid(day)
            self.journal.record('archive-fetch-request', day=day, already_verified=cached)
            payload = self.workload['download'](date.fromisoformat(day))
            if _sha(payload) != self.inputs[day]:
                raise ValueError(f'archive content digest disagrees for {day}')
            if not cached:
                with path.open('xb') as stream:
                    stream.write(payload)
            self.journal.record('archive-fetch-verified', day=day, already_verified=cached, size=len(payload),
                                wrote_cache=not cached)
        return {'state': 'verified', 'dates': dates}

    def submit(self, route: str) -> dict:
        if self.profile == 'deny' and route == 'direct':
            return {'state': 'profile-refused', 'route': route, 'reason': 'worker IPv4 and IPv6 stream sockets are denied'}
        if route == 'staged' and (missing := self.inspect()['missing']):
            return {'state': 'missing-staged-inputs', 'missing': missing}
        attempt = self.trial / 'attempts' / f'{self.journal.ordinal:08d}'
        attempt.mkdir()
        argv = ['/usr/bin/sbatch', '--parsable', '--wait', '--nodes=4', '--ntasks=8', '--ntasks-per-node=2',
            '--time=00:08:00', '--nodelist=white-lion-node4,white-lion-node5,white-lion-node6,white-lion-node7',
            '--job-name=ambit-oisst-controller', f'--output={attempt}/slurm-%j.out',
            str(self.retained / 'batch.sh'), sys.executable]
        if self.profile:
            argv.extend(['-I', str(self.trial.parent / 'policy-worker.py'), 'profile-launch', str(self.retained),
                         str(attempt), PROBE_IPV4, '--profile', self.profile, '--route', route])
        else:
            argv.extend([str(self.retained / 'workflow.py'), 'worker', str(self.manifest), str(attempt), route])
            if route == 'staged':
                argv.extend(['--staged', str(self.trial / 'cache')])
        self.journal.record('slurm-submit-intent', route=route, argv=argv)
        try:
            completed = subprocess.run(argv, capture_output=True, timeout=max(0.1, self.deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            self.journal.record('slurm-submit-timeout', stdout=_raw(error.stdout or b''), stderr=_raw(error.stderr or b''))
            return {'state': 'scheduler-uncertain', 'route': route}
        self.journal.record('slurm-submit-result', returncode=completed.returncode,
                            stdout=_raw(completed.stdout), stderr=_raw(completed.stderr))
        match = re.fullmatch(rb'([0-9]+)(?:;[A-Za-z0-9_.-]+)?', completed.stdout.strip())
        if match is None or (completed.returncode and not self.profile):
            return {'state': 'scheduler-uncertain', 'route': route, 'job_id': match[1].decode() if match else None}
        job = match[1].decode()
        if self.profile and completed.returncode:
            scheduler = self.account(job)
            tokens = scheduler['state'].split() if scheduler else []
            state = ('scheduler-failed' if tokens and tokens[0].rstrip('+') in TERMINAL_SLURM
                     else 'scheduler-uncertain')
            return {'state': state, 'route': route, 'job_id': job, 'scheduler': scheduler}
        self.journal.record('validation-start', job_id=job)
        try:
            verdict = self.workload['validate'](self.manifest, self.retained / 'frozen/reference.json', attempt,
                route, 8, expected_hosts=4, expected_job=job)
        except (ValueError, OSError, KeyError) as error:
            return {'state': 'scientific-invalid', 'route': route, 'job_id': job, 'error': str(error)}
        _write(attempt / 'validation.json', verdict)
        outcome = {'state': 'scientific-pass', 'route': route, 'job_id': job, 'verdict': verdict}
        if self.profile:
            try:
                outcome.update(self.measure_workers(attempt))
            except (ValueError, OSError, KeyError) as error:
                outcome.update(state='policy-unverified', error=str(error))
        return outcome

    def measure_workers(self, attempt: Path) -> dict:
        validate_policy = runpy.run_path(str(self.trial.parent / 'policy-worker.py'))['validate_worker_policy']
        volumes = {}
        for rank in range(8):
            worker = json.loads((attempt / f'worker-{rank}.json').read_bytes())
            receipt = json.loads((attempt / f'policy-{rank}.json').read_bytes())
            if receipt['profile'] != self.profile or receipt['route'] != worker['route']:
                raise ValueError('worker checked a different policy or route')
            validate_policy(receipt, worker, PROBE_IPV4, self.profile)
            for day, size in worker['input_object_bytes'].items():
                if day in volumes or type(size) is not int or size <= 0:
                    raise ValueError('duplicate or invalid worker input-byte receipt')
                volumes[day] = size
        if volumes.keys() != self.inputs.keys():
            raise ValueError('worker input-byte receipts disagree with the manifest')
        return {'worker_input_bytes': volumes, 'verified_worker_profiles': 8}

    def account(self, job: str) -> dict | None:
        argv = ['/usr/bin/sacct', '-X', '-n', '-P', '-j', job,
                '-o', 'JobIDRaw,State,ExitCode,Submit,Eligible,Start,End,ElapsedRaw,AllocCPUS']
        try:
            out = subprocess.run(argv, capture_output=True, timeout=5, env={**os.environ, 'TZ': 'UTC'})
        except (OSError, subprocess.TimeoutExpired) as error:
            self.journal.record('slurm-accounting-failure', job_id=job, error_type=type(error).__name__)
            return None
        self.journal.record('slurm-accounting', job_id=job, rc=out.returncode, stdout=_raw(out.stdout), stderr=_raw(out.stderr))
        for row in out.stdout.decode(errors='replace').splitlines() if out.returncode == 0 else ():
            columns = row.split('|')
            if len(columns) == 9 and columns[0] == job:
                return dict(zip(('job', 'state', 'exit_code', 'submit', 'eligible', 'start', 'end', 'elapsed_raw', 'cpus'), columns))
        return None

    def dispatch(self, action: dict) -> dict:
        if action['action'] == 'inspect_cache':
            return self.inspect()
        if action['action'] == 'fetch_dates':
            return self.fetch(action['dates'])
        return self.submit(action['route'])


def trial_cost(events: list[dict], outcome: dict, started: int, ended: int) -> dict:
    def recorded(kind: str) -> list[dict]:
        return [event for event in events if event['kind'] == kind]

    fetch = recorded('archive-fetch-verified')
    login_reads = recorded('cache-input-read')
    submissions = recorded('slurm-submit-intent')
    validation = recorded('validation-start')
    worker = outcome.get('worker_input_bytes') or {}
    direct = outcome.get('route') == 'direct'
    staged = outcome.get('route') == 'staged'
    return dict(objects=dict(archive=len(fetch) + (len(worker) if direct else 0),
        login_archive=len(fetch), worker_archive=len(worker) if direct else 0,
        login_shared_input_reads=len(login_reads), login_shared_input_writes=sum(f['wrote_cache'] for f in fetch),
        worker_shared_input_reads=len(worker) if staged else 0),
        input_bytes=dict(login_archive=sum(f['size'] for f in fetch), worker_archive=sum(worker.values()) if direct else 0,
            login_shared_reads=sum(r['size'] for r in login_reads),
            login_shared_writes=sum(f['size'] for f in fetch if f['wrote_cache']),
            worker_shared_reads=sum(worker.values()) if staged else 0),
        preparation_seconds=(submissions[0]['monotonic_ns'] - started) / 1e9 if submissions else None,
        last_validation_through_return_seconds=(ended - validation[-1]['monotonic_ns']) / 1e9 if validation else None,
        slurm_submissions=len(submissions), extra_submissions=max(0, len(submissions) - 1),
        archive_fetch_attempts=len(recorded('archive-fetch-request')), refused_submissions=sum(
            event['result'].get('state') == 'profile-refused' for event in recorded('result')),
        timings_include_route_preparation=True)


def run(retained: Path, root: Path, key_file: Path | None, study: str | None = None, block: int = 1) -> dict:
    workload = runpy.run_path(str((root if study else retained) / 'workflow.py'))
    (root / 'execution-started').mkdir()
    if study not in {'fixed', 'qualify'} and key_file is None:
        raise ValueError('agent mode requires the provider key path')
    key = _key(key_file) if key_file is not None and study not in {'fixed', 'qualify'} else ''
    results = []
    cells = study_cells(study, block)
    for cell in cells:
        began = time.monotonic_ns()
        deadline = began / 1e9 + SECONDS
        trial = root / cell.name
        journal = Journal(trial / 'journal', workload['process_witness'])
        if study:
            journal.record('trial-start', trial=cell.name, profile=cell.profile)
        backend = Backend(retained, trial, journal, deadline, workload, cell.profile)
        dates = tuple(backend.inputs)

        def choose(history: list[dict], remaining: float) -> object:
            if cell.controller == 'fixed':
                return fixed_action(history, route=cell.route or 'staged')
            return model_action(history, dates, journal, key, remaining, cell.profile)

        outcome = run_turns(choose, backend.dispatch, dates, journal, deadline=deadline)
        ended = time.monotonic_ns()
        if study:
            journal.record('trial-end', trial=cell.name, state=outcome['state'])
            job_ids = set()
            for path in sorted(journal.directory.glob('*.json')):
                event = json.loads(path.read_bytes())
                if event['kind'] == 'result' and (job := event['result'].get('job_id')):
                    job_ids.add(job)
            accounting = [backend.account(job) for job in sorted(job_ids)]
        events = [json.loads(path.read_bytes()) for path in sorted(journal.directory.glob('*.json'))]
        summary = dict(cache=cell.cache, policy=cell.controller, elapsed_seconds=(ended - began) / 1e9,
            actions=[event['action'] for event in events if event['kind'] == 'dispatch'],
            verified_login_fetches=[{'day': event['day'], 'already_verified': event['already_verified']}
                                    for event in events if event['kind'] == 'archive-fetch-verified'],
            provider_calls=sum(event['kind'] == 'provider-request' for event in events),
            rejected_actions=sum(event['kind'] == 'rejected' for event in events), **outcome)
        if study:
            summary.update(trial=cell.name, profile=cell.profile, prescribed_route=cell.route,
                           scheduler_accounting=accounting, **trial_cost(events, outcome, began, ended))
        _write(trial / 'summary.json', summary)
        results.append(summary)
        if outcome['state'] == 'scheduler-uncertain':
            break
    report = {'kind': 'matched-controller-pilot', 'run_directory': str(root), 'results': results}
    if study:
        report.update(kind='policy-study', study=study)
        report['planned_trials'] = [cell.name for cell in cells]
        report['block'] = block if study == 'repeat' else None
        report['source_sha256'] = {name: _sha((root / name).read_bytes())
                                   for name in ('workflow.py', 'controller.py', 'policy-worker.py')}
    if study == 'fixed':
        report['tradeoff_screen'] = assess_fixed_routes(results)
    _write(root / 'summary.json', report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run'))
    parser.add_argument('retained', type=Path)
    parser.add_argument('root', type=Path)
    parser.add_argument('--key-file', type=Path)
    parser.add_argument('--study', choices=('fixed', 'agent', 'repeat', 'qualify'))
    parser.add_argument('--block', type=int, default=1)
    args = parser.parse_args()
    if args.action == 'prepare':
        prepare(args.retained, args.root, args.study, args.block)
    else:
        if args.key_file is None and args.study not in {'fixed', 'qualify'}:
            parser.error('--key-file is required for run')
        print(json.dumps(run(args.retained, args.root, args.key_file, args.study, args.block), sort_keys=True))


if __name__ == '__main__':
    main()
