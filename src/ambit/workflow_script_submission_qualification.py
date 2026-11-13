"""Source-bound native qualification driver, runnable beside a pinned archive.

Uses the existing production execution adapter. No collector or scientific oracle
claim follows from this bounded nominal/explicit-repair qualification.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import time
from typing import Any, Callable, Iterable
import zipfile

from src.ambit.lammps_workflow_protocol import (
    lammps_workflow_runtime_facts, lammps_workflow_state_machine, lammps_workflow_tool_contract,
)
from src.ambit.lammps_workflow_scheduler_linux import (
    LammpsWorkflowSchedulerLinux, LammpsWorkflowSchedulerLinuxConfiguration,
)
from src.ambit.schemas.operation_records import DecisionSourceType
from src.ambit.schemas.workflow_command_request import WorkflowCommandRequest
from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest, WorkflowScriptReference
from src.ambit.storage.json_lammps_task_oracle import decode_lammps_task_specification
from src.ambit.storage.json_workflow_runtime_facts import decode_workflow_runtime_facts, encode_workflow_runtime_facts
from src.ambit.storage.json_workflow_tool_protocol import encode_workflow_state_machine, encode_workflow_tool_contract
from src.ambit.workflow_command_execution import (
    CommandEnvironment, ReadOnlyCommandFile, _trusted_file, execute_workflow_command, load_command_environment,
)


FAILURE_SCRIPT = b"printf 'explicit repair required\\n' >&2\nexit 7\n"


def validate_node_inventory(observed: list[str], eligible: list[str], excluded: list[str]) -> None:
    """The complete inventory must partition into staged and excluded hosts."""
    lists = (observed, eligible, excluded)
    if (any(not isinstance(items, list) or any(not isinstance(node, str) or
            re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', node) is None for node in items) for items in lists)
            or any(len(items) != len(set(items)) for items in lists)
            or excluded != sorted(excluded) or eligible != sorted(eligible)
            or len(eligible) < 4 or set(eligible) & set(excluded)
            or set(observed) != set(eligible) | set(excluded)):
        raise ValueError('scheduler inventory differs from the staged and explicitly excluded compute set')


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_once(path: Path, payload: bytes, *, public: bool = False) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
        if public:
            os.fchmod(stream.fileno(), 0o444)


def regular(path: Path, *, limit: int = 16 * 1024 * 1024, nonempty: bool = False) -> bytes:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError(f'qualification file is unavailable or unsafe: {path}') from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit or (nonempty and info.st_size == 0):
            raise ValueError(f'unsafe or empty qualification file: {path}')
        with os.fdopen(os.dup(fd), 'rb') as stream:
            payload = stream.read(limit + 1)
        after = os.fstat(fd)
        if len(payload) != info.st_size or (info.st_mtime_ns, info.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError(f'changing qualification file: {path}')
        return payload
    finally:
        os.close(fd)


def check_attempt(control: Path, data: Path, *, expected_returncode: int, ranks: int) -> dict[str, object]:
    """Check retained host-side witnesses; a wrapper exit alone is insufficient."""
    if expected_returncode not in (0, 7):
        raise ValueError('unsupported qualification outcome')
    execution = regular(control / 'execution.returncode')
    checker = regular(control / 'restart-validation.returncode')
    if execution != f'{expected_returncode}\n'.encode():
        raise ValueError('execution return code disagrees')
    expected_checker = 125 if expected_returncode == 7 else 0
    if checker != f'{expected_checker}\n'.encode():
        raise ValueError('checker return code disagrees')
    stdout, stderr = regular(data / 'task.stdout'), regular(data / 'task.stderr')
    if expected_returncode == 7:
        if b'explicit repair required' not in stderr:
            raise ValueError('failure diagnostic is missing')
        outputs = {}
    else:
        actual = sorted(line for line in stdout.decode('utf-8').splitlines() if line.startswith('AMBIT_SCRIPT_RANK='))
        expected = sorted(f'AMBIT_SCRIPT_RANK={rank}/{ranks}' for rank in range(ranks))
        if actual != expected:
            raise ValueError('rank context witnesses disagree')
        outputs = {name: sha(regular(data / name, nonempty=True)) for name in ('final.data', 'final.restart')}
    return {'execution_returncode': expected_returncode, 'checker_returncode': expected_checker,
            'task_succeeded': expected_returncode == 0, 'stdout_sha256': sha(stdout),
            'stderr_sha256': sha(stderr), 'output_sha256': outputs}


def diagnostics(cases: Iterable[tuple[Any, Any, Any]]) -> dict[str, object]:
    """Retain bounded tails; full originals remain in their attempt directories."""
    result = {}
    for _, facts, _ in cases:
        for ordinal in (1, 2):
            control = Path(facts.workspace_path) / 'attempts' / f'attempt-{ordinal}'
            for name in ('batch.stdout', 'batch.stderr', 'execution.returncode', 'restart-validation.returncode',
                         'work/task.stdout', 'work/task.stderr', 'work/restart-validation.stderr'):
                path = control / name
                fd = None
                try:
                    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode):
                        raise ValueError('diagnostic source is not a regular file')
                    offset = max(0, info.st_size - 65536)
                    os.lseek(fd, offset, os.SEEK_SET)
                    tail = os.read(fd, 65536)
                    result[str(path)] = {'size_bytes_at_read': info.st_size, 'offset': offset,
                        'tail_base64': base64.b64encode(tail).decode('ascii'), 'tail_sha256': sha(tail)}
                except FileNotFoundError:
                    continue
                except (OSError, ValueError) as exc:
                    result[str(path)] = {'error': str(exc)}
                finally:
                    if fd is not None:
                        os.close(fd)
    return result


def wait_terminal(scheduler: LammpsWorkflowSchedulerLinux, facts: Any, attempt_id: str, *, timeout_seconds: int,
                  progress: Callable[[dict[str, object]], None],
                  clock: Callable[[], float] = time.monotonic,
                  sleep: Callable[[float], None] = time.sleep) -> Any:
    """Bound one explicit qualification polling policy; never submit or cancel."""
    deadline = clock() + timeout_seconds
    while True:
        if clock() >= deadline:
            raise TimeoutError('qualification job deadline expired; job stop is not established')
        observed = scheduler.observe_attempt(facts, attempt_id=attempt_id)
        progress({'event': 'scheduler-observation', 'job': attempt_id, 'reason': observed.reason,
                  'transitions': list(observed.transitions)})
        if observed.reason != 'attempt-observed':
            raise ValueError('scheduler query outcome is unknown')
        if observed.transitions in (('attempt-completed',), ('attempt-failed',)):
            return observed
        if observed.transitions != ('attempt-running',):
            raise ValueError('unexpected scheduler observation')
        sleep(min(2, max(0, deadline - clock())))


def prepare(deployment: dict[str, object]) -> dict[str, object]:
    """Root-only materialization of exact profiles/facts for the two fresh runs."""
    if os.geteuid() != 0:
        raise ValueError('qualification preparation requires the administrator')
    if 'excluded_nodes' not in LammpsWorkflowSchedulerLinuxConfiguration.__dataclass_fields__:
        raise ValueError('runtime archive lacks explicit scheduler exclusions; rebuild before qualification')
    root = Path(deployment['root'])
    archive = root / 'runtime.pyz'
    _trusted_file(archive, deployment['runtime_sha256'])
    with zipfile.ZipFile(archive) as bundle:
        for member, name in (
                ('src/ambit/controller_scheduler_operation_normalizer.py', 'normalizer.py'),
                ('src/ambit/lammps_task_oracle.py', 'validator.py')):
            write_once(root / name, bundle.read(member), public=True)
    task = regular(root / 'input.lammps')
    restart = regular(root / 'restart-validation.in')
    specification_bytes = regular(root / 'task-specification.json')
    specification = decode_lammps_task_specification(specification_bytes)
    if specification.input_sha256 != sha(task) or specification.expected_mpi_ranks != 8:
        raise ValueError('frozen eight-rank qualification fixture disagrees')
    policy = b'Native authored Slurm interface qualification: nominal and explicit diagnostic/edit/retry; no model API or scientific result.\n'
    write_once(root / 'qualification-policy.txt', policy, public=True)
    contract = encode_workflow_tool_contract(lammps_workflow_tool_contract())
    machine = encode_workflow_state_machine(lammps_workflow_state_machine())
    write_once(root / 'tool-contract.json', contract, public=True)
    write_once(root / 'state-machine.json', machine, public=True)
    configuration: dict[str, object] = {'schema_version': 'ambit.workflow-script-native-test/v0.1'}
    tools = deployment['tools']
    for case in ('nominal', 'repair'):
        case_root = root / case
        run_id = deployment['id'] + '-' + case
        profile = CommandEnvironment(
            run_id=run_id, runtime=Path(tools['apptainer']['path']), runtime_sha256=tools['apptainer']['sha256'],
            image=root / 'workflow.sif', image_sha256=deployment['image_sha256'],
            workspace=case_root / 'work', scratch=case_root / 'scratch',
            maximum_seconds=15, maximum_output_bytes=262144,
            read_only_files=(ReadOnlyCommandFile(root / 'input.lammps', sha(task), '/inputs/input.lammps'),
                             ReadOnlyCommandFile(root / 'restart-validation.in', sha(restart), '/checker/restart-validation.in')))
        profile_payload = canonical(profile.as_document())
        write_once(case_root / 'profile.json', profile_payload, public=True)
        evidence = Path(deployment['evidence_root']) / case
        facts = lammps_workflow_runtime_facts(run_id=run_id, workspace_path=str(evidence / 'workspace'),
            scratch_path=str(evidence / 'scratch'), task_input_sha256=sha(task),
            task_specification_sha256=sha(specification_bytes), validator_sha256=sha(regular(root / 'validator.py')),
            system_prompt_sha256=sha(policy), task_prompt_sha256=sha(policy), tool_contract_sha256=sha(contract),
            state_machine_sha256=sha(machine), nodes=4, min_nodes=4, mpi_ranks=8, time_limit_seconds=300)
        facts_payload = encode_workflow_runtime_facts(facts)
        write_once(case_root / 'runtime-facts.json', facts_payload, public=True)
        scheduler = {'scheduler_cluster': deployment['scheduler_cluster'],
                     'decision_source_type': 'deterministic-rule',
                     'decision_source_identity': 'workflow-script-qualification:0.1',
                     'command_timeout_seconds': 30,
                     'excluded_nodes': deployment['excluded_nodes']}
        for name in ('sbatch', 'scontrol', 'scancel', 'srun', 'apptainer', 'shell'):
            scheduler[name + '_path'] = tools[name]['path']
            scheduler[name + '_sha256'] = tools[name]['sha256']
        for name, path in (('sif', root / 'workflow.sif'), ('task_input', root / 'input.lammps'),
                           ('restart_input', root / 'restart-validation.in'), ('normalizer', root / 'normalizer.py')):
            scheduler[name + '_path'] = str(path)
            scheduler[name + '_sha256'] = deployment['image_sha256'] if name == 'sif' else sha(regular(path))
        configuration[case] = {'environment': str(case_root / 'profile.json'), 'environment_sha256': sha(profile_payload),
                               'facts': str(case_root / 'runtime-facts.json'), 'facts_sha256': sha(facts_payload),
                               'scheduler': scheduler}
    payload = canonical(configuration)
    write_once(root / 'configuration.json', payload, public=True)
    return {'configuration': str(root / 'configuration.json'), 'configuration_sha256': sha(payload),
            'verification': 'prepared-not-executed'}


def load_case(case: dict[str, object]) -> tuple[CommandEnvironment, Any, LammpsWorkflowSchedulerLinuxConfiguration]:
    if set(case) != {'environment', 'environment_sha256', 'facts', 'facts_sha256', 'scheduler'}:
        raise ValueError('qualification case fields disagree')
    profile = load_command_environment(Path(case['environment']), case['environment_sha256'])
    facts = decode_workflow_runtime_facts(_trusted_file(Path(case['facts']), case['facts_sha256'], retain=True))
    if profile.run_id != facts.run_id:
        raise ValueError('qualification run identities disagree')
    values = dict(case['scheduler'])
    if 'excluded_nodes' in values:
        values['excluded_nodes'] = tuple(values['excluded_nodes'])
    for key, value in tuple(values.items()):
        if key.endswith('_path'):
            values[key] = Path(value)
    values['decision_source_type'] = DecisionSourceType(values['decision_source_type'])
    if values['decision_source_type'] is not DecisionSourceType.DETERMINISTIC_RULE:
        raise ValueError('scripted qualification must not claim model decisions')
    config = LammpsWorkflowSchedulerLinuxConfiguration(**values)
    return profile, facts, config


def run_case(name: str, case: dict[str, object], *,
             progress: Callable[[dict[str, object]], None]) -> dict[str, object]:
    profile, facts, config = load_case(case)
    if name not in ('nominal', 'repair'):
        raise ValueError('qualification case is not declared')
    if Path(facts.workspace_path).exists() or Path(facts.scratch_path).exists():
        raise FileExistsError('qualification run roots already exist; never silently resume')
    scheduler = LammpsWorkflowSchedulerLinux(config, command_environment=profile)
    if scheduler.prepare_run(facts).reason != 'workspace-created':
        raise ValueError('qualification workspace preparation failed')
    protected = {item.source: regular(item.source) for item in profile.read_only_files}
    input_mount = next(item.destination for item in profile.read_only_files if item.source == config.task_input_path)
    success = ("printf 'AMBIT_SCRIPT_RANK=%s/%s\\n' \"$PMI_RANK\" \"$PMI_SIZE\"\n"
               "exec /opt/ambit/lammps/bin/lmp -in " + shlex.quote(input_mount) + " -log /work/log.lammps\n").encode()
    scripts = (FAILURE_SCRIPT, success) if name == 'repair' else (success,)
    attempts = []
    active = None
    try:
        for index, payload in enumerate(scripts):
            command = WorkflowCommandRequest(('/bin/sh', '-c', 'cat > /work/native-script.sh'), '/work', payload,
                                             min(10, profile.maximum_seconds))
            authored = execute_workflow_command(profile, command)
            write_once(Path(facts.workspace_path) / f'author-{index + 1}.json',
                       canonical({'request': command.as_document(), 'result': authored.as_document()}))
            if authored.termination_reason != 'exited' or authored.returncode != 0:
                raise ValueError('native script authoring failed')
            request = WorkflowLaunchRequest(facts.resources.nodes, facts.resources.mpi_ranks,
                        script=WorkflowScriptReference('/work/native-script.sh', sha(payload)))
            submitted = scheduler.submit_attempt(facts, recovery=index > 0,
                                                  launch=WorkflowLaunchRequest.from_document(request.as_document()))
            if submitted.reason != 'attempt-created' or not submitted.attempt_id:
                raise ValueError('submission outcome not established; retained receipts require reconciliation')
            active = submitted.attempt_id
            progress({'event': 'submitted', 'case': name, 'job': active, 'script_sha256': sha(payload)})
            control = scheduler.attempt_directory(facts, attempt_id=active)
            if regular(control / 'operational-script.sh') != payload:
                raise ValueError('retained script bytes disagree')
            observed = wait_terminal(scheduler, facts, active, timeout_seconds=facts.resources.time_limit_seconds + 300,
                                     progress=progress)
            job = active
            active = None
            data = scheduler.attempt_data_directory(facts, attempt_id=job)
            summary = check_attempt(control, data, expected_returncode=7 if payload == FAILURE_SCRIPT else 0,
                                    ranks=facts.resources.mpi_ranks)
            expected_transition = ('attempt-failed',) if payload == FAILURE_SCRIPT else ('attempt-completed',)
            if observed.transitions != expected_transition:
                raise ValueError('scheduler and task outcomes disagree')
            if payload == FAILURE_SCRIPT:
                if (control.parent / 'attempt-2').exists():
                    raise ValueError('retry occurred before explicit diagnosis')
                write_once(Path(facts.workspace_path) / 'diagnosis.json', canonical({
                    'source': str(data / 'task.stderr'), 'sha256': sha(regular(data / 'task.stderr')),
                    'decision': 'explicitly-author-success-script-and-submit-one-recovery'}))
            attempts.append({'job': job, 'script_sha256': sha(payload), 'plan_sha256': sha(regular(control / 'attempt-plan.json')),
                             'binding_sha256': sha(regular(control / 'scheduler-binding.json')), 'witnesses': summary})
        if len({item['job'] for item in attempts}) != len(scripts):
            raise ValueError('submission identity reused')
        for path, before in protected.items():
            if regular(path) != before:
                raise ValueError('protected source changed')
        first = Path(facts.workspace_path) / 'attempts/attempt-1/operational-script.sh'
        if regular(first) != scripts[0]:
            raise ValueError('first attempt script was overwritten')
        return {'case': name, 'run_id': facts.run_id, 'attempts': attempts,
                'configuration_sha256': sha(canonical(case)), 'verification': 'pass',
                'full_workflow_qualified': False, 'scientific_measurement': False}
    finally:
        if active is not None:
            try:
                receipt = scheduler.cancel_attempt(facts, attempt_id=active)
                progress({'event': 'explicit-qualification-cleanup', 'job': active, 'reason': receipt.reason,
                          'stopped_established': False})
            except Exception as exc:
                progress({'event': 'cleanup-outcome-unknown', 'job': active, 'error': str(exc)})


def run(configuration: dict[str, object], deployment: dict[str, object]) -> dict[str, object]:
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise ValueError('native qualification requires an unprivileged Linux identity')
    if set(configuration) != {'schema_version', 'nominal', 'repair'} or configuration['schema_version'] != 'ambit.workflow-script-native-test/v0.1':
        raise ValueError('qualification configuration fields disagree')
    cases = [load_case(configuration[name]) for name in ('nominal', 'repair')]
    if len({case[1].run_id for case in cases}) != 2 or len({case[1].workspace_path for case in cases}) != 2:
        raise ValueError('qualification cases reuse an identity or workspace')
    root = Path(deployment['evidence_root'])
    progress_path = root / 'progress.jsonl'
    with progress_path.open('x') as stream:
        def progress(value):
            record = {'monotonic_seconds': time.monotonic(), **value}
            stream.write(canonical(record).decode())
            stream.flush()
            print(json.dumps(record, sort_keys=True), flush=True)
        try:
            config = cases[0][2]
            # Inventory is a preflight, not an action attributed to a model.
            argv = (str(config.scontrol_path), 'show', 'nodes', '--oneliner')
            result = subprocess.run(argv, capture_output=True, timeout=30, check=False)
            write_once(root / 'scheduler-inventory.json', canonical({'argv': argv, 'returncode': result.returncode}))
            write_once(root / 'scheduler-inventory.stdout', result.stdout)
            write_once(root / 'scheduler-inventory.stderr', result.stderr)
            nodes = re.findall(r'(?:^|\n)NodeName=([^\s]+)', result.stdout.decode('utf-8'))
            if result.returncode != 0:
                raise ValueError('scheduler inventory query failed; no jobs submitted')
            validate_node_inventory(nodes, deployment['eligible_nodes'], deployment['excluded_nodes'])
            if any(list(case[2].excluded_nodes) != deployment['excluded_nodes'] for case in cases):
                raise ValueError('scheduler configuration exclusions disagree with the frozen deployment')
            reports = []
            for name in ('nominal', 'repair'):
                report = run_case(name, configuration[name], progress=progress)
                write_once(root / f'{name}-qualification.json', canonical(report))
                reports.append(report)
            jobs = [item['job'] for report in reports for item in report['attempts']]
            if len(jobs) != 3 or len(set(jobs)) != 3:
                raise ValueError('the two cases did not produce three distinct job identities')
            write_once(root / 'diagnostics.json', canonical(diagnostics(cases)))
            report = {'schema_version': 'ambit.workflow-script-submission-qualification/v0.1',
                      'qualification_id': deployment['id'], 'runtime_sha256': deployment['runtime_sha256'],
                      'driver_sha256': deployment['driver_sha256'], 'deployment_sha256': sha(canonical(deployment)),
                      'configuration_sha256': sha(canonical(configuration)), 'verification': 'pass',
                      'eligible_nodes': deployment['eligible_nodes'], 'excluded_nodes': deployment['excluded_nodes'],
                      'scope': 'four-node-eight-rank-authored-script-nominal-and-explicit-repair',
                      'cases': reports, 'job_count': 3, 'scientific_measurement': False,
                      'full_workflow_qualified': False, 'model_api_called': False}
            write_once(root / 'qualification.json', canonical(report))
            return report
        except Exception as exc:
            if not (root / 'diagnostics.json').exists():
                write_once(root / 'diagnostics.json', canonical(diagnostics(cases)))
            write_once(root / 'failure.json', canonical({'error_type': type(exc).__name__, 'detail': str(exc),
                       'verification': 'failed', 'scientific_measurement': False}))
            raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'run'))
    parser.add_argument('--deployment', type=Path, required=True)
    parser.add_argument('--deployment-sha256', required=True)
    parser.add_argument('--configuration', type=Path)
    parser.add_argument('--configuration-sha256')
    args = parser.parse_args(argv)
    try:
        deployment_bytes = _trusted_file(args.deployment, args.deployment_sha256, retain=True)
        deployment = json.loads(deployment_bytes)
        fields = {'schema_version', 'id', 'root', 'evidence_root', 'runtime_sha256', 'image_sha256',
                  'driver_sha256', 'playbook_sha256', 'scheduler_cluster', 'eligible_nodes', 'excluded_nodes', 'tools', 'host_receipts'}
        if (not isinstance(deployment, dict) or set(deployment) != fields
                or canonical(deployment) != deployment_bytes
                or deployment['schema_version'] != 'ambit.workflow-script-deployment/v0.2'):
            raise ValueError('deployment is invalid or noncanonical')
        _trusted_file(Path(__file__), deployment['driver_sha256'])
        _trusted_file(Path(deployment['root']) / 'runtime.pyz', deployment['runtime_sha256'])
        if args.action == 'prepare':
            result = prepare(deployment)
        else:
            if args.configuration is None or args.configuration_sha256 is None:
                raise ValueError('both configuration and pin are required')
            payload = _trusted_file(args.configuration, args.configuration_sha256, retain=True)
            configuration = json.loads(payload)
            if canonical(configuration) != payload:
                raise ValueError('configuration is noncanonical')
            result = run(configuration, deployment)
        print(json.dumps(result, sort_keys=True), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f'ambit-workflow-script-qualification: {type(exc).__name__}: {exc}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
