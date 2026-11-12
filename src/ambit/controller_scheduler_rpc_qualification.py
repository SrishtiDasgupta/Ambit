"""Scoped native RPC/workflow integration qualification using existing capture cells."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from . import controller_capture_qualification as base
from . import controller_scheduler_execution_qualification as execution
from . import controller_scheduler_reconciliation_qualification as lifecycle
from . import controller_scheduler_native_lifecycle_qualification as native
from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _manifest
from .controller_scheduler_rpc import materialize_scheduler_rpc, verify_scheduler_rpc
from .controller_coverage import materialize_controller_coverage, verify_controller_coverage
from .controller_scheduler_coverage import SchedulerCoverageSource
from .production_native_run_registry import ProductionNativeRunRegistry
from .production_native_run_evidence_cli import require_pinned_runtime

SCHEMA = 'ambit.controller-scheduler-rpc-qualification/v0.1'


def require_cell(case: str, report: dict) -> None:
    """Check native semantics independently of command stdout and helper exit."""
    if (case not in execution.CASES or report['operation_inventory_complete'] is not False
            or report['platform_qualified'] is not False):
        raise ValueError('RPC qualification scope disagrees')
    attributed = [row for row in report['operations'] if row['workflow_attribution'] == 'confirmed']
    if case == 'no-client':
        if attributed or any(row.get('workflow_attribution') == 'confirmed' for row in report['client_transport_failures']):
            raise ValueError('RPC no-client control contains attributed requests')
        return
    matches = [row for row in attributed if row['operation'] == 'scheduler.query'
               and row.get('decoded_request', {}).get('message_type') == 2021]
    if len(matches) != 1:
        raise ValueError('RPC qualification requires exactly one attributed native job query')
    row = matches[0]
    if (row['contract_task_id'] != report['task_id'] or row['target'] != {'kind': 'job', 'job_id': 2147483646}
            or row['decoded_request']['protocol_version'] != 11008
            or row['outcome'] != 'service-reported-nonzero' or row['return_code'] != 2017
            or row['delivery'] != 'client-receive-observed' or row['permission_decision'] != 'unknown'
            or row['job_terminal_state'] != 'unknown'):
        raise ValueError('RPC qualification native target, actor or outcome disagrees')


def qualify(*, config: dict, source_manifest_sha256: str, client_capture: Path, client_sha256: str,
        service_capture: Path, service_sha256: str, destination: Path, expected_manifest_sha256: str | None = None) -> dict:
    """Replay the declared query controls or one native lifecycle, with raw sources."""
    direct = config.get('schema_version') == native.CONFIG_SCHEMA
    harness = lifecycle if direct else execution
    cases = (lifecycle.CASE,) if direct else execution.CASES
    config = harness.validate_configuration(config)
    if not direct and config['query_job_id'] != 2147483646:
        raise ValueError('RPC qualification requires the declared nonexistent-job selector')
    original = harness.verify_qualification(config, source_manifest_sha256)
    root = Path(original['package'])
    store = ControllerCaptureStore(root=base._capture_root(config),
        registry=ProductionNativeRunRegistry(root=base._REGISTRY, read_only=True),
        runtime_sha256=config['producer_runtime_sha256'])
    source = dict(schema_version=SCHEMA, configuration=config, source_manifest_sha256=source_manifest_sha256,
        client_capture=str(client_capture), client_sha256=client_sha256,
        service_capture=str(service_capture), service_sha256=service_sha256)
    replay = expected_manifest_sha256 is not None
    if replay:
        store._directory(destination)
        expected_names = {'source-binding.json', 'qualification.json', 'SHA256SUMS', *cases,
                          *(case + '-coverage' for case in cases)}
        if {path.name for path in destination.iterdir()} != expected_names:
            raise ValueError('RPC qualification package inventory disagrees')
        marker = store._read(destination / 'SHA256SUMS')
        if (hashlib.sha256(marker).hexdigest() != expected_manifest_sha256
                or marker != _manifest(destination, store.trusted_uid)
                or store._read(destination / 'source-binding.json') != _canonical(source)):
            raise ValueError('RPC qualification input or manifest disagrees')
    else:
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        store._directory(destination.parent)
        destination.mkdir(mode=0o700)
        store._write(destination / 'source-binding.json', _canonical(source))
    cells = []
    for case in cases:
        captured = root / 'cells' / case / 'launch'
        receipt = json.loads(store._read(captured / 'launch-result.json'))
        launch_pin = json.loads(store._read(root / 'cells' / case / 'source.json'))['launch']
        output = destination / case
        coverage = destination / (case + '-coverage')
        if replay:
            prior = json.loads(store._read(destination / 'qualification.json'))
            cell = next(item for item in prior['cells'] if item['case'] == case)
            result = verify_scheduler_rpc(store=store, directory=output,
                expected_manifest_sha256=cell['rpc_manifest_sha256'], runtime_sha256=config['runtime_sha256'])
            integrated = verify_controller_coverage(store=store, directory=coverage,
                expected_manifest_sha256=cell['coverage_manifest_sha256'], runtime_sha256=config['runtime_sha256'])
        else:
            result = materialize_scheduler_rpc(store=store, process_capture=captured / 'process-capture',
                process_manifest_sha256=receipt['process_capture']['manifest_sha256'],
                client_capture=client_capture, client_sha256=client_sha256,
                service_capture=service_capture, service_sha256=service_sha256,
                runtime_sha256=config['runtime_sha256'], destination=output)
            integrated = materialize_controller_coverage(store=store, launch_output=captured,
                launch_manifest_sha256=launch_pin, runtime_sha256=config['runtime_sha256'], destination=coverage,
                rpc_source=SchedulerCoverageSource(output, result['manifest_sha256'], config['runtime_sha256']))
        if (result['run_id'] != config['qualification_id'] + '-' + case
                or result['process_capture_manifest_sha256'] != receipt['process_capture']['manifest_sha256']
                or integrated['launch_manifest_sha256'] != launch_pin):
            raise ValueError('RPC qualification cell source substitution')
        rows = [json.loads(line) for line in (output / 'operations.jsonl').read_bytes().splitlines()]
        acceptance = {}
        if direct:
            if any(row.get('workflow_attribution') == 'confirmed' for row in result['client_transport_failures']):
                raise ValueError('native lifecycle has attributed transport failures')
            acceptance = native.require_rpc_actions(rows, task_id=result['task_id'], job_id=original['cells'][0]['job_id'])
        else:
            require_cell(case, {**result, 'operations': rows})
        adapter = integrated['scheduler_coverage']['native_rpc_adapter']
        coverage_source = json.loads(store._read(coverage / 'source-binding.json'))
        if (adapter['manifest_sha256'] != result['manifest_sha256'] or adapter['operations'] != rows
                or coverage_source['rpc_source'] != SchedulerCoverageSource(
                    output, result['manifest_sha256'], config['runtime_sha256']).document()
                or integrated['controller_coverage_admitted'] is not False):
            raise ValueError('RPC qualification production coverage disagrees')
        cells.append(dict(acceptance, case=case, rpc_manifest_sha256=result['manifest_sha256'],
            coverage_manifest_sha256=integrated['manifest_sha256'],
            confirmed_observation_count=result['confirmed_observation_count'],
            unknown_outcome_count=result['unknown_outcome_count']))
    report = dict(schema_version=SCHEMA,
        scope='non-gateway-owned-job-lifecycle' if direct else 'non-gateway-job-query-workflow-attribution', cells=cells,
        verification='pass', gateway_required=False, full_workflow_qualified=False,
        all_scheduler_access_covered=False, scientific_measurement=False,
        submit_signal_rpc_qualified=direct, not_applicable_established=False)
    if replay:
        if (store._read(destination / 'qualification.json') != _canonical(report)
                or marker != _manifest(destination, store.trusted_uid)):
            raise ValueError('RPC qualification semantic replay disagrees')
    else:
        store._write(destination / 'qualification.json', _canonical(report))
        marker = _manifest(destination, store.trusted_uid)
        store._write(destination / 'SHA256SUMS', marker)
        store._sync_directories(destination, destination.parent)
    return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('run', 'verify'))
    for field in ('configuration', 'client-capture', 'service-capture', 'destination'):
        parser.add_argument('--' + field, type=Path, required=True)
    for field in ('configuration-sha256', 'source-manifest-sha256', 'client-sha256', 'service-sha256'):
        parser.add_argument('--' + field, required=True)
    parser.add_argument('--manifest-sha256')
    args = parser.parse_args(argv)
    try:
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('RPC qualification requires trusted Linux administration')
        payload = base.trusted_file(args.configuration, mode=0o400)
        config = json.loads(payload)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256 or payload != _canonical(config):
            raise ValueError('RPC qualification configuration digest disagrees')
        if (args.action == 'verify') != (args.manifest_sha256 is not None):
            raise ValueError('RPC qualification replay requires exactly one manifest pin')
        require_pinned_runtime(Path(config['runtime']), config['runtime_sha256'])
        report = qualify(config=config, source_manifest_sha256=args.source_manifest_sha256,
            client_capture=args.client_capture, client_sha256=args.client_sha256,
            service_capture=args.service_capture, service_sha256=args.service_sha256,
            destination=args.destination, expected_manifest_sha256=args.manifest_sha256)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(65, 'ambit-controller-scheduler-rpc-qualification: ' + str(exc) + '\n')
    print(_canonical(report).decode(), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
