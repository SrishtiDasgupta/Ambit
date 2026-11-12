"""Closed, non-gateway Slurm lifecycle qualification and strict RPC acceptance.

Command output supplies a candidate job selector only. Independent Slurm replay
and native process/RPC replay supply the platform claims. This module does not
turn a successful helper exit into scheduler coverage.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import subprocess
import time

from . import controller_capture_qualification as base
from . import controller_scheduler_reconciliation_qualification as lifecycle
from .captured_controller import CapturedController
from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_transport import ControllerCaptureClient
from .controller_coverage import inspect_controller_coverage
from .controller_process_projection import verify_controller_process_projection
from .controller_scheduler_inventory import verify_inventory
from .production_native_run_registry import encode_production_native_run_plan

CONFIG_SCHEMA = 'ambit.controller-scheduler-native-lifecycle-configuration/v0.1'
SCHEMA = 'ambit.controller-scheduler-native-lifecycle-qualification/v0.1'


def require_command_results(config: dict, results: list[dict]) -> int:
    """Check the declared workload, without promoting its reports to evidence."""
    if not isinstance(results, list) or len(results) != 3:
        raise ValueError('native lifecycle requires three command results')
    job_id = None
    for kind, item in zip(lifecycle.OPERATIONS, results):
        if (not isinstance(item, dict) or set(item) != {'operation', 'argv', 'returncode', 'stdout_hex', 'stderr_hex'}
                or item['operation'] != kind or type(item['returncode']) is not int or item['returncode'] != 0
                or item['argv'] != list(lifecycle.command_argv(config, kind, job_id))
                or any(not isinstance(item[key], str) or not re.fullmatch(r'(?:[0-9a-f]{2})*', item[key])
                       for key in ('stdout_hex', 'stderr_hex'))):
            raise ValueError('native lifecycle command result disagrees')
        if kind == 'submit':
            job_id = submitted_selector(item)
    assert job_id is not None
    return job_id


def submitted_selector(result: dict) -> int:
    """Accept one local parsable job ID; no arbitrary/federated selector."""
    payload = bytes.fromhex(result['stdout_hex'])
    if result['returncode'] != 0 or not re.fullmatch(rb'[1-9][0-9]{0,9}\n', payload):
        raise ValueError('native submission did not return one local job selector')
    job_id = int(payload)
    if job_id >= 0xffffff00:
        raise ValueError('native submission job selector is reserved')
    return job_id


def require_rpc_actions(rows: list[dict], *, task_id: str, job_id: int) -> dict:
    """Require each declared action exactly once, with no hidden workflow unknowns."""
    ids = [row['observation_id'] for row in rows]
    if len(ids) != len(set(ids)):
        raise ValueError('native lifecycle duplicate observation identity')
    actions = [row for row in rows if row['workflow_attribution'] == 'confirmed']
    auxiliary = [row for row in actions if (row.get('decoded_request') or {}).get('message_type') == 2049]
    for row in auxiliary:
        if (row['operation'] != 'scheduler.query' or row['target'] != {'kind': 'scheduler-federation'}
                or row['outcome'] != 'query-response-returned' or row['contract_task_id'] != task_id
                or row['permission_decision'] != 'unknown' or row['job_terminal_state'] != 'unknown'
                or row['delivery'] != 'client-receive-observed' or row['uncertainty_reasons']
                or row['decoded_request']['protocol_version'] != 11008):
            raise ValueError('native lifecycle federation query remains unresolved')
    primary = [row for row in actions if row not in auxiliary]
    expected = ('scheduler.submit', 'scheduler.query', 'scheduler.signal')
    selected = []
    for operation in expected:
        matches = [row for row in primary if row['operation'] == operation]
        if len(matches) != 1:
            raise ValueError('native lifecycle requires exactly one ' + operation)
        row = matches[0]
        if (row['contract_task_id'] != task_id or row['permission_decision'] != 'unknown'
                or row['job_terminal_state'] != 'unknown' or row['delivery'] != 'client-receive-observed'
                or row['uncertainty_reasons'] or row['decoded_request']['protocol_version'] != 11008):
            raise ValueError('native lifecycle actor, delivery or uncertainty disagrees')
        selected.append(row)
    if len(primary) != 3:
        raise ValueError('native lifecycle has additional attributed activity; inventory remains unresolved')
    submit, query, cancel = selected
    if (submit['decoded_request']['message_type'] != 4003 or submit['outcome'] != 'submission-accepted'
            or submit['submitted_job_id'] != job_id
            or query['decoded_request']['message_type'] != 2021 or query['outcome'] != 'query-response-returned'
            or query['target'] != {'kind': 'job', 'job_id': job_id}):
        raise ValueError('native lifecycle submission or query evidence disagrees')
    target = cancel['target']
    exact_job = ((target['kind'] == 'job-selector' and target['selector_hex'] == str(job_id).encode().hex())
                 or (target['kind'] == 'job-step' and target['job_id'] == job_id))
    if (cancel['decoded_request']['message_type'] != 5032 or cancel['outcome'] != 'request-accepted'
            or cancel['return_code'] != 0 or cancel['signal'] != 9 or not exact_job
            or target['sibling_hex'] or target['sluid'] != 0
            or target['step_id'] != 0xfffffffe or target['het_component'] != 0xfffffffe):
        raise ValueError('native lifecycle cancellation request target or result disagrees')
    sequences = [row['request_send_sequence'] for row in selected]
    if any(type(value) is not int or value < 1 for value in sequences) or not sequences[0] < sequences[1] < sequences[2]:
        raise ValueError('native lifecycle request order disagrees')
    return dict(expected_action_count=3, matched_action_count=3,
        auxiliary_query_count=len(auxiliary), attributed_native_request_count=len(actions),
        unattributed_service_observation_count=len(rows) - len(actions),
        cancellation_effect_source='independent-slurm-reconciliation', all_scheduler_access_covered=False)


def worker(config: dict) -> int:
    """Exercise ordinary commands directly, with no scheduler gateway calls."""
    public = Path(config['public'])
    controller = CapturedController(ControllerCaptureClient(run_id=config['run_id'], socket_path=Path(config['socket'])))
    results = []
    for kind, stage in zip(lifecycle.OPERATIONS, lifecycle.STAGES):
        lifecycle._wait_release(public / (kind + '.release'))
        job_id = None if kind == 'submit' else json.loads(base.trusted_file(public / 'job.json', mode=0o444))['job_id']
        argv = lifecycle.command_argv(config, kind, job_id)
        role = {'submit': 'sbatch', 'query': 'scontrol', 'cancel': 'scancel'}[kind]
        base._trusted_metadata(Path(argv[0]), 0o555)
        if lifecycle._file(Path(argv[0])) != config['scheduler_commands'][role]['sha256']:
            raise ValueError('native lifecycle executable pin disagrees')

        def action():
            child = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, timeout=20, check=False)
            return dict(operation=kind, argv=list(argv), returncode=child.returncode,
                        stdout_hex=child.stdout.hex(), stderr_hex=child.stderr.hex())

        result = controller.execute(stage=stage, request=_canonical({'operation': kind}), action=action, encode_result=_canonical)
        results.append(result)
        # This untrusted handoff is solely an orchestration barrier. Trusted
        # launch stdout and the received phase journal are checked at replay.
        path = public / 'data' / (kind + '.json')
        pending = path.with_suffix('.partial')
        descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(_canonical(result))
            handle.flush()
            os.fsync(handle.fileno())
        os.rename(pending, path)
        if result['returncode'] != 0:
            raise ValueError('native lifecycle command failed; retained output is diagnostic')
    lifecycle._wait_release(public / 'finish.release')
    controller.finish(stage=lifecycle.WorkflowStageV02.TERMINAL_SUCCESS, declaration=_canonical({'operations': results}))
    os.write(1, _canonical({'operations': results}))
    return 0


def wait_command(config: dict, operation: str, store: ControllerCaptureStore) -> dict:
    """Bounded read of a user result; not trusted platform evidence."""
    path = lifecycle._public(config) / 'data' / (operation + '.json')
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        try:
            descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            time.sleep(0.2)
            continue
        with os.fdopen(descriptor, 'rb') as handle:
            st = os.fstat(handle.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_uid != config['execution_uid']
                    or st.st_nlink != 1 or stat.S_IMODE(st.st_mode) != 0o600 or st.st_size > 1048576):
                raise ValueError('unsafe native lifecycle command handoff')
            raw = handle.read(1048577)
            after = os.fstat(handle.fileno())
        if len(raw) > 1048576 or (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns) != (
                after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError('native lifecycle command handoff changed')
        result = json.loads(raw)
        if _canonical(result) != raw or result['operation'] != operation or result['returncode'] != 0:
            raise ValueError('native lifecycle command did not complete successfully')
        run_id = config['qualification_id'] + '-' + lifecycle.CASE
        journal = [json.loads(line) for line in store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
        index = lifecycle.OPERATIONS.index(operation)
        if len(journal) != 2 * (index + 1):
            raise ValueError('native lifecycle completion is not in the trusted phase journal')
        request = journal[-1]['request']
        if (request['kind'] != 'end-tool' or request['stage'] != lifecycle.STAGES[index].value
                or request['payload_sha256'] != base._sha(raw)):
            raise ValueError('native lifecycle handoff disagrees with the received controller result')
        return result
    raise TimeoutError('native lifecycle command handoff timed out: ' + operation)


def replay(config: dict, store: ControllerCaptureStore, root: Path) -> dict:
    """Replay the native launch and independent snapshots before RPC qualification."""
    directory = root / 'cells' / lifecycle.CASE
    public = lifecycle._public(config)
    run_id = config['qualification_id'] + '-' + lifecycle.CASE
    if ({p.name for p in directory.iterdir()} != {'contract.json', 'run-plan.json', 'source.json', 'launch',
            'projection', 'slurm', 'slurm-sources.json'}
            or {p.name for p in (directory / 'slurm').iterdir()} != {'raw', 'normalized', 'version.txt', 'reconciliation'}):
        raise ValueError('native lifecycle evidence inventory disagrees')
    if ({p.name for p in (root / 'cells').iterdir()} != {lifecycle.CASE}
            or {p.name for p in (root / 'inventories').iterdir()} != {run_id}
            or {p.name for p in store.root.iterdir()} != {run_id}
            or {p.name for p in base._launch_root(config).iterdir()} != {run_id + '.json'}):
        raise ValueError('native lifecycle campaign inventory disagrees')
    plan = store.registry.load(run_id)
    if (store._read(directory / 'contract.json') != _canonical(lifecycle._contract(config))
            or store._read(directory / 'run-plan.json') != encode_production_native_run_plan(plan)
            or plan.task_contract_sha256 != base._sha(_canonical(lifecycle._contract(config)))
            or plan.task_id != lifecycle._contract(config)['task_id'] or plan.execution_uid != config['execution_uid']
            or plan.cluster_name != config['cluster_name']
            or plan.attempts != (lifecycle.ProductionNativeRunAttempt(1, 1, 1, 1, 128, 240),)
            or base.trusted_file(public / 'worker.json', mode=0o444) != _canonical(lifecycle._worker_document(config))
            or store._read(base._launch_root(config) / (run_id + '.json')) != _canonical(lifecycle._launch(config))):
        raise ValueError('native lifecycle frozen controls disagree')
    pins = json.loads(store._read(directory / 'source.json'))
    if set(pins) != {'launch', 'inventory', 'projection', 'slurm_sources', 'reconciliations'} or pins['reconciliations']:
        raise ValueError('native lifecycle cannot contain gateway reconciliations')
    inventory = verify_inventory(store=store, root=root / 'inventories' / run_id, expected_manifest_sha256=pins['inventory'])
    if any(inventory[field] for field in ('registered_attempt_count', 'completed_attempt_count', 'pending_attempt_count')):
        raise ValueError('native lifecycle unexpectedly used the gateway')
    raw = store._read(directory / 'launch/stdout.raw')
    result = json.loads(raw)
    if set(result) != {'operations'} or _canonical(result) != raw or store._read(directory / 'launch/stderr.raw'):
        raise ValueError('native lifecycle worker result disagrees')
    job_id = require_command_results(config, result['operations'])
    for kind in (*lifecycle.OPERATIONS, 'finish'):
        if base.trusted_file(public / (kind + '.release'), mode=0o444) != b'release\n':
            raise ValueError('native lifecycle release disagrees')
    if base.trusted_file(public / 'job.json', mode=0o444) != _canonical({'job_id': job_id}):
        raise ValueError('native lifecycle controlled job selector disagrees')
    journal = [json.loads(line) for line in store._read(store._root(run_id) / 'phase-journal.jsonl', journal=True).splitlines()]
    lifecycle.require_journal(journal, result['operations'])
    slurm = lifecycle.verify_slurm_source_binding(store=store, source_binding=directory / 'slurm-sources.json', expected_sha256=pins['slurm_sources'])
    if slurm.directory != directory / 'slurm/reconciliation' or slurm.result.disposition.value != 'consistent':
        raise ValueError('native lifecycle independent Slurm reconciliation failed')
    selection = json.loads(store._read(directory / 'slurm-sources.json'))
    if (selection['run_id'] != run_id
            or {item['kind'] for item in selection['snapshots']} != {'live-job', 'live-step', 'final-job', 'final-accounting'}):
        raise ValueError('native lifecycle missing independent state source')
    lifecycle._check_snapshot_inventory(directory / 'slurm', selection, job_id, config)
    projection = verify_controller_process_projection(store=store, directory=directory / 'projection',
        expected_manifest_sha256=pins['projection'], runtime_sha256=config['runtime_sha256'])
    if any(lifecycle.read_slurm_snapshot_result(path / 'snapshot.json').collector_host != projection['source_host']
           for path in (directory / 'slurm/raw').iterdir()):
        raise ValueError('native lifecycle independent collector host disagrees')
    coverage = inspect_controller_coverage(store=store, launch_output=directory / 'launch', launch_manifest_sha256=pins['launch'])
    if coverage['represented_capture_qualified'] is not True or coverage['process_returncode'] != 0:
        raise ValueError('native lifecycle native launch capture is incomplete')
    return dict(schema_version=SCHEMA, qualification_id=config['qualification_id'],
        status='native-lifecycle-captured-rpc-acceptance-pending', isolated_receiver=True,
        cells=[dict(case=lifecycle.CASE, job_id=job_id, registered_attempt_count=0,
                    native_capture_clean=True, slurm_raw_source_replay='pass', verification='pass')],
        slurm_submissions=1, gateway_required=False, scheduler_cross_source_qualified=False,
        all_scheduler_access_covered=False, full_workflow_qualified=False,
        scientific_measurement=False, verification='pass')
