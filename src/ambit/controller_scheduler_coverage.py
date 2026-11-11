"""Source-replayed scheduler applicability for one exact controller capture.

Selected reconciled operations establish observed applicability. They cannot
prove a complete operation inventory or non-applicability from an empty set.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .controller_capture import ControllerCaptureStore
from .controller_process_projection import _digest
from .controller_scheduler_reconciliation import verify_controller_scheduler_reconciliation
from .storage.json_controller_scheduler_operation import decode_controller_scheduler_operation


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


def replay_scheduler_coverage(*, store: ControllerCaptureStore, sources: tuple[SchedulerCoverageSource, ...],
        run_id: str, task_id: str, process_capture_manifest_sha256: str,
        controller_process_identity: str, source_host: str, clock_domain_id: str) -> dict[str, object]:
    """Reject foreign/duplicate evidence and preserve each verified binding outcome."""
    _digest(process_capture_manifest_sha256)
    if (not isinstance(sources, tuple) or any(not isinstance(item, SchedulerCoverageSource) for item in sources)):
        raise ValueError('scheduler coverage source inventory is invalid')
    if len({source.directory for source in sources}) != len(sources):
        raise ValueError('duplicate scheduler coverage source')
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
        observation = decode_controller_scheduler_operation(store._read(Path(binding['gateway']) / 'observation.json'))
        if observation.run_id != run_id:
            raise ValueError('scheduler coverage gateway run disagrees')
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
    return {'schema_version': 'ambit.controller-scheduler-coverage/v0.1',
            'applicability': 'observed-applicable' if confirmed_count else 'unresolved',
            'selected_operation_count': len(operations), 'confirmed_operation_count': confirmed_count,
            'unresolved_operation_count': len(operations) - confirmed_count,
            'all_selected_operations_reconciled': bool(operations) and confirmed_count == len(operations),
            'operation_inventory_complete': False, 'not_applicable_established': False,
            'scope': 'selected-controller-gateway-operations', 'operations': operations,
            'full_workflow_qualified': False, 'verification': 'pass'}
