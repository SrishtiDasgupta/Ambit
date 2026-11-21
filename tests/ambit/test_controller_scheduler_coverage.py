from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.controller_scheduler_coverage import SchedulerCoverageSource, replay_scheduler_coverage
from src.ambit.controller_scheduler_reconciliation import materialize_controller_scheduler_reconciliation
from src.ambit.schemas.controller_scheduler_operation import ControllerSchedulerOperationKind
from tests.ambit.test_controller_scheduler_reconciliation import sources


def fixture(tmp_path, monkeypatch, **changes):
    options, frozen = sources(tmp_path, monkeypatch, **changes)
    directory = tmp_path / 'reconciliation'
    result = materialize_controller_scheduler_reconciliation(**options, destination=directory)
    projection_input = json.loads((options['controller_projection'] / 'source-binding.json').read_bytes())
    actor = options['store']._load(frozen.run_id)[0].subject
    source = SchedulerCoverageSource(directory, result['manifest_sha256'], options['runtime_sha256'])
    args = dict(store=options['store'], run_id=frozen.run_id, task_id=frozen.task_id,
                process_capture_manifest_sha256=projection_input['process_capture_manifest_sha256'],
                controller_process_identity=actor.process_identity, source_host=actor.source_host,
                clock_domain_id='linux-boottime:' + actor.boot_id)
    return source, args


@pytest.mark.parametrize('kind', list(ControllerSchedulerOperationKind))
def test_observed_applicability_requires_real_reconciliation_replay(tmp_path, monkeypatch, kind):
    source, args = fixture(tmp_path, monkeypatch, kind=kind)
    before = {str(p): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()}
    result = replay_scheduler_coverage(sources=(source,), **args)
    assert result['applicability'] == 'observed-applicable'
    assert result['confirmed_operation_count'] == 1
    assert result['all_selected_operations_reconciled'] is True
    assert result['operation_inventory_complete'] is False
    assert result['operations'][0]['operation'] == kind.value
    assert {str(p): p.read_bytes() for p in tmp_path.rglob('*') if p.is_file()} == before


def test_failed_query_keeps_failed_outcome_and_confirmed_attribution(tmp_path, monkeypatch):
    source, args = fixture(tmp_path, monkeypatch, kind=ControllerSchedulerOperationKind.QUERY, command_rc=1)
    result = replay_scheduler_coverage(sources=(source,), **args)
    assert result['confirmed_operation_count'] == 1
    assert result['operations'][0]['outcome'] == 'failed'


def test_private_gateway_observation_is_read_with_its_own_custody_rules(tmp_path, monkeypatch):
    import stat
    source, args = fixture(tmp_path, monkeypatch)
    binding = json.loads((source.directory / 'source-binding.json').read_bytes())
    path = Path(binding['gateway']) / 'observation.json'
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(ValueError, match='unsafe controller capture source'):
        args['store']._read(path)
    assert replay_scheduler_coverage(sources=(source,), **args)['confirmed_operation_count'] == 1


def test_no_operations_cannot_prove_scheduler_non_applicability(tmp_path, monkeypatch):
    _source, args = fixture(tmp_path, monkeypatch)
    result = replay_scheduler_coverage(sources=(), **args)
    assert result['applicability'] == 'unresolved'
    assert result['all_selected_operations_reconciled'] is False
    assert result['operation_inventory_complete'] is False


def test_valid_but_unresolved_gateway_binding_stays_unresolved(tmp_path, monkeypatch):
    source, args = fixture(tmp_path, monkeypatch, unrelated_gateway=True)
    result = replay_scheduler_coverage(sources=(source,), **args)
    assert result['applicability'] == 'unresolved'
    assert result['unresolved_operation_count'] == 1
    assert result['all_selected_operations_reconciled'] is False
    assert result['operations'][0]['reason'] == 'gateway-process-lineage-unresolved'


@pytest.mark.parametrize('field,value', [('run_id', 'foreign-run'), ('task_id', 'foreign-task'),
    ('process_capture_manifest_sha256', '0' * 64), ('controller_process_identity', 'foreign-process'),
    ('source_host', 'foreign-host'), ('clock_domain_id', 'foreign-clock')])
def test_rejects_foreign_capture_or_controller_identity(tmp_path, monkeypatch, field, value):
    source, args = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='scheduler coverage'):
        replay_scheduler_coverage(sources=(source,), **{**args, field: value})


def test_rejects_duplicate_sources_and_resealed_foreign_task(tmp_path, monkeypatch):
    import shutil
    from src.ambit.controller_capture import _canonical
    from src.ambit.controller_process_capture import _manifest
    source, args = fixture(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='duplicate'):
        replay_scheduler_coverage(sources=(source, source), **args)
    duplicate = tmp_path / 'duplicate-reconciliation'
    shutil.copytree(source.directory, duplicate)
    alias = SchedulerCoverageSource(duplicate, source.manifest_sha256, source.runtime_sha256)
    with pytest.raises(ValueError, match='duplicate'):
        replay_scheduler_coverage(sources=(source, alias), **args)
    assessment = source.directory / 'assessment.json'
    value = json.loads(assessment.read_bytes())
    value['contract_task_id'] = 'foreign-task'
    assessment.chmod(0o600)
    assessment.write_bytes(_canonical(value))
    assessment.chmod(0o400)
    marker = source.directory / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(source.directory, args['store'].trusted_uid))
    marker.chmod(0o400)
    changed = SchedulerCoverageSource(source.directory, hashlib.sha256(marker.read_bytes()).hexdigest(), source.runtime_sha256)
    with pytest.raises(ValueError, match='replay'):
        replay_scheduler_coverage(sources=(changed,), **args)
