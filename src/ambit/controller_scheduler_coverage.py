"""Optional gateway reconciliation adapter for one exact controller capture.

Selected reconciled operations establish observed applicability. They cannot
prove a complete operation inventory or non-applicability from an empty set.
General controller admission uses scheduler_evidence_coverage; registration is
an adapter-specific consistency check, not a universal observation requirement.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore
from .controller_process_projection import _digest
from .controller_scheduler_reconciliation import verify_controller_scheduler_reconciliation
from .storage.json_controller_scheduler_operation import decode_controller_scheduler_operation
from .controller_scheduler_inventory import verify_inventory
from .production_native_run_evidence import _file
from .controller_scheduler_operation_linux import _read_regular as _gateway_bytes


@dataclass(frozen=True)
class SchedulerCoverageSource:
    directory: Path
    manifest_sha256: str
    runtime_sha256: str

    def __post_init__(self) -> None:
        if (not isinstance(self.directory, Path) or not self.directory.is_absolute()
                or '..' in self.directory.parts):
            raise ValueError('scheduler coverage directory is invalid')
        _digest(self.manifest_sha256)
        _digest(self.runtime_sha256)

    def document(self) -> dict[str, str]:
        return {'directory': str(self.directory), 'manifest_sha256': self.manifest_sha256,
                'runtime_sha256': self.runtime_sha256}


@dataclass(frozen=True)
class SchedulerInventorySource:
    directory: Path
    manifest_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.directory, Path) or not self.directory.is_absolute() or '..' in self.directory.parts:
            raise ValueError('scheduler inventory source directory is invalid')
        _digest(self.manifest_sha256)

    def document(self) -> dict[str, str]:
        return {'directory': str(self.directory), 'manifest_sha256': self.manifest_sha256}


def replay_scheduler_coverage(*, store: ControllerCaptureStore, sources: tuple[SchedulerCoverageSource, ...],
        run_id: str, task_id: str, process_capture_manifest_sha256: str,
        controller_process_identity: str, source_host: str, clock_domain_id: str,
        inventory_source: SchedulerInventorySource | None = None) -> dict[str, object]:
    """Reject foreign/duplicate evidence and preserve each verified binding outcome."""
    _digest(process_capture_manifest_sha256)
    if (not isinstance(sources, tuple) or any(not isinstance(item, SchedulerCoverageSource) for item in sources)):
        raise ValueError('scheduler coverage source inventory is invalid')
    if len({source.directory for source in sources}) != len(sources):
        raise ValueError('duplicate scheduler coverage source')
    inventory = None
    if inventory_source is not None:
        if not isinstance(inventory_source, SchedulerInventorySource):
            raise ValueError('scheduler inventory source type is invalid')
        inventory = verify_inventory(store=store, root=inventory_source.directory,
                                     expected_manifest_sha256=inventory_source.manifest_sha256)
        if (inventory['run_id'] != run_id or inventory['task_id'] != task_id
                or inventory['process_capture_manifest_sha256'] != process_capture_manifest_sha256):
            raise ValueError('scheduler coverage inventory belongs to another capture')
    operations = []
    seen = set()
    for source in sorted(sources, key=lambda item: str(item.directory)):
        report = verify_controller_scheduler_reconciliation(store=store, directory=source.directory,
            expected_manifest_sha256=source.manifest_sha256, runtime_sha256=source.runtime_sha256)
        binding = json.loads(store._read(source.directory / 'source-binding.json'))
        projection = Path(binding['controller_projection'])
        projection_input = json.loads(store._read(projection / 'source-binding.json'))
        projection_report = json.loads(store._read(projection / 'summary.json'))
        if (report['run_id'] != run_id or projection_report['run_id'] != run_id
                or projection_report['task_id'] != task_id
                or projection_input['process_capture_manifest_sha256'] != process_capture_manifest_sha256
                or projection_report['controller_process_identity'] != controller_process_identity
                or projection_report['source_host'] != source_host
                or projection_report['clock_domain_id'] != clock_domain_id):
            raise ValueError('scheduler coverage projection or controller scope disagrees')
        observation = decode_controller_scheduler_operation(_gateway_bytes(
            Path(binding['gateway']) / 'observation.json', 'replayed scheduler gateway observation'))
        if observation.run_id != run_id:
            raise ValueError('scheduler coverage gateway run disagrees')
        if inventory is not None:
            registered = [entry for entry in inventory['attempts'] if entry['sequence'] == observation.source_sequence]
            if (len(registered) != 1 or registered[0]['operation_id'] != observation.operation_id
                    or registered[0]['request_sha256'] != _file(Path(binding['gateway']) / 'request.json')
                    or (registered[0]['gateway_manifest_sha256'] is not None
                        and registered[0]['gateway_manifest_sha256'] != binding['gateway_manifest_sha256'])):
                raise ValueError('scheduler coverage operation was not registered in this inventory')
        identities = (('operation-id', observation.operation_id), ('source-sequence', observation.source_sequence),
                      ('source-operation', report['source_operation_record_id']),
                      ('bound-operation', report['bound_operation_record_id']))
        if any(identity in seen for identity in identities):
            raise ValueError('duplicate scheduler coverage operation or sequence')
        seen.update(identities)
        confirmed = report['status'] == 'confirmed'
        if confirmed and (report['contract_task_id'] != task_id
                or report['controller_process_vertex_id'] != controller_process_identity
                or report['source_host'] != source_host or report['clock_domain_id'] != clock_domain_id
                or report['slurm_job_identity'] is None):
            raise ValueError('scheduler coverage confirmed binding disagrees')
        operations.append({'operation_id': observation.operation_id, 'source_sequence': observation.source_sequence,
                           'operation': observation.operation.value, 'outcome': observation.outcome.value,
                           'status': report['status'], 'reason': report['reason'],
                           'slurm_job_identity': report['slurm_job_identity'],
                           'source_operation_record_id': report['source_operation_record_id'],
                           'bound_operation_record_id': report['bound_operation_record_id'],
                           'reconciliation_manifest_sha256': source.manifest_sha256})
        # The subordinate verifier replays its entire tree. Bind the copied
        # metadata used for this cross-package join across a second replay too.
        if report != verify_controller_scheduler_reconciliation(store=store, directory=source.directory,
                expected_manifest_sha256=source.manifest_sha256, runtime_sha256=source.runtime_sha256):
            raise ValueError('scheduler coverage source changed during replay')
    operations.sort(key=lambda item: item['source_sequence'])
    confirmed_count = sum(item['status'] == 'confirmed' for item in operations)
    selected_sequences = {item['source_sequence'] for item in operations}
    omitted = ([] if inventory is None else [entry['sequence'] for entry in inventory['attempts']
                                             if entry['sequence'] not in selected_sequences])
    if inventory_source is not None and inventory != verify_inventory(store=store, root=inventory_source.directory,
            expected_manifest_sha256=inventory_source.manifest_sha256):
        raise ValueError('scheduler coverage inventory changed during replay')
    return {'schema_version': 'ambit.controller-scheduler-coverage/v0.2',
            'applicability': 'observed-applicable' if confirmed_count else 'unresolved',
            'selected_operation_count': len(operations), 'confirmed_operation_count': confirmed_count,
            'unresolved_operation_count': len(operations) - confirmed_count,
            'all_selected_operations_reconciled': bool(operations) and confirmed_count == len(operations),
            'operation_inventory_complete': False, 'not_applicable_established': False,
            'registered_inventory_closed': inventory is not None,
            'registered_attempt_count': None if inventory is None else inventory['registered_attempt_count'],
            'pending_registered_attempt_count': None if inventory is None else inventory['pending_attempt_count'],
            'omitted_registered_sequences': omitted,
            'registered_attempts_reconciled': (inventory is not None and not omitted
                and inventory['pending_attempt_count'] == 0 and confirmed_count == len(operations)),
            'scope': 'selected-controller-gateway-operations', 'operations': operations,
            'full_workflow_qualified': False, 'verification': 'pass'}
