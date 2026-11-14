from __future__ import annotations

import pytest

from src.ambit.controller_coverage import assess_controller_coverage


def receipts():
    return {'process': {'process_channel_clean': True},
            'filesystem': {'filesystem_channel_clean': True},
            'executable': {'executable_channel_clean': True, 'unresolved_executable_count': 0},
            'network': {'network_channel_clean': True},
            'credential': {'request_boundary_count': 5, 'annotation_count': 0,
                           'continuous_coverage': False, 'descendant_coverage': False}}


def test_clean_capture_never_substitutes_for_missing_applicability():
    report = assess_controller_coverage(receipts(), journal_count=5)
    assert report['represented_capture_qualified'] is True
    assert report['controller_coverage_admitted'] is False
    assert report['unresolved_applicability'] == ['scheduler', 'apptainer', 'device-accelerator']
    assert report['credential_scope'] == 'enrolled-process-at-authenticated-request-boundaries'


@pytest.mark.parametrize('role,field', [('process', 'process_channel_clean'),
    ('filesystem', 'filesystem_channel_clean'), ('executable', 'executable_channel_clean'),
    ('network', 'network_channel_clean')])
@pytest.mark.parametrize('bad', [False, 1, 'true', None])
def test_loss_or_claimed_boolean_cannot_pass_channel_gate(role, field, bad):
    evidence = receipts()
    evidence[role][field] = bad
    report = assess_controller_coverage(evidence, journal_count=5)
    assert report['represented_capture_qualified'] is False
    assert role in report['incomplete_components']


def test_unresolved_executables_and_missing_snapshots_remain_blockers():
    evidence = receipts()
    evidence['executable']['unresolved_executable_count'] = 1
    evidence['credential']['request_boundary_count'] = 4
    report = assess_controller_coverage(evidence, journal_count=5)
    assert report['incomplete_components'] == ['executable', 'credential']


@pytest.mark.parametrize('count', [0, 1])
def test_passive_occurrences_never_satisfy_the_older_content_identity_gate(count):
    evidence = receipts()
    evidence['executable'].update(schema_version='ambit.controller-executable-capture/v0.2',
        content_identity='not-established', unresolved_executable_count=count)
    report = assess_controller_coverage(evidence, journal_count=5)
    assert 'executable' in report['incomplete_components']
    component = next(c for c in report['components'] if c['component'] == 'executable')
    assert component['scope'] == 'passive-successful-exec-occurrences-and-recorded-arguments'
    assert report['represented_capture_qualified'] is False


@pytest.mark.parametrize('change', ['missing-role', 'extra-role', 'zero-boundaries', 'bool-boundaries',
                                  'continuous-claim', 'descendant-claim'])
def test_unsupported_scope_or_receipt_inventory_fails_closed(change):
    evidence, count = receipts(), 5
    if change == 'missing-role': del evidence['network']
    elif change == 'extra-role': evidence['device-accelerator'] = {'not_applicable': True}
    elif change == 'zero-boundaries': count = 0
    elif change == 'bool-boundaries': count = True
    elif change == 'continuous-claim': evidence['credential']['continuous_coverage'] = True
    else: evidence['credential']['descendant_coverage'] = True
    with pytest.raises(ValueError): assess_controller_coverage(evidence, journal_count=count)


def test_caller_cannot_turn_a_diagnostic_report_into_admission():
    evidence = receipts()
    evidence['process'].update(controller_coverage_admitted=True, unresolved_applicability=[], full_workflow_qualified=True)
    report = assess_controller_coverage(evidence, journal_count=5)
    assert report['controller_coverage_admitted'] is False
    assert report['full_workflow_qualified'] is False
    assert report['unresolved_applicability']


def test_controller_coverage_uses_native_evidence_without_gateway_registration():
    from src.ambit.controller_coverage import attach_scheduler_assessment

    evidence = receipts()
    evidence['executable'].update(manifest_sha256='a' * 64, successful_exec_observation_count=3)
    evidence['network'].update(manifest_sha256='b' * 64, channel={'event_count': 4})
    report = attach_scheduler_assessment(
        assess_controller_coverage(evidence, journal_count=5), receipts=evidence,
    )
    scheduler = report['scheduler_coverage']
    assert scheduler['gateway_required'] is False
    assert scheduler['gateway_adapter'] is None
    assert {item['source_kind'] for item in scheduler['sources']} == {
        'native-executable-capture', 'native-network-capture',
    }
    assert report['unresolved_applicability'] == ['scheduler', 'apptainer', 'device-accelerator']
    assert 'scheduler-access-outside-registered-gateway' not in report['admission_blockers']
    assert 'scheduler-operation-inventory-incomplete' in report['admission_blockers']
    assert report['controller_coverage_admitted'] is False


def test_optional_reconciliation_never_removes_container_device_or_inventory_gates(tmp_path, monkeypatch):
    from src.ambit.controller_coverage import attach_scheduler_assessment
    from src.ambit.controller_scheduler_coverage import replay_scheduler_coverage
    from tests.ambit.test_controller_scheduler_coverage import fixture

    source, arguments = fixture(tmp_path, monkeypatch)
    gateway = replay_scheduler_coverage(sources=(source,), **arguments)
    evidence = receipts()
    evidence['executable'].update(manifest_sha256='a' * 64, successful_exec_observation_count=3)
    evidence['network'].update(manifest_sha256='b' * 64, channel={'event_count': 4})
    report = attach_scheduler_assessment(
        assess_controller_coverage(evidence, journal_count=5), receipts=evidence, gateway=gateway,
    )
    assert report['unresolved_applicability'] == ['apptainer', 'device-accelerator']
    assert {'apptainer', 'device-accelerator', 'scheduler-operation-inventory-incomplete'} <= set(report['admission_blockers'])
    assert report['scheduler_coverage']['operations'] == gateway['operations']
    assert report['controller_coverage_admitted'] is False


def test_old_capture_cannot_enter_current_coverage_epoch(tmp_path, monkeypatch):
    from tests.ambit.test_controller_capture_qualification import cell
    from src.ambit.controller_coverage import inspect_controller_coverage
    store, directory, source = cell(tmp_path, monkeypatch, paired=True, executable=True)
    with pytest.raises(ValueError, match='v0.6'):
        inspect_controller_coverage(store=store, launch_output=directory / 'launch',
            launch_manifest_sha256=source['launch_manifest_sha256'])


def test_package_replays_upstream_and_rejects_a_resealed_admission_claim(tmp_path, monkeypatch):
    import hashlib
    from src.ambit import controller_coverage as module
    from src.ambit.controller_capture import _canonical
    from tests.ambit.test_controller_capture import store
    captured, _ = store(tmp_path)
    captured.runtime_sha256 = 'a' * 64
    report = assess_controller_coverage(receipts(), journal_count=5)
    calls = []
    def upstream(**kwargs):
        calls.append(kwargs)
        return dict(report)
    monkeypatch.setattr(module, 'inspect_controller_coverage', upstream)
    destination = tmp_path / 'coverage'
    result = module.materialize_controller_coverage(store=captured, launch_output=tmp_path / 'launch',
        launch_manifest_sha256='b' * 64, destination=destination, runtime_sha256='c' * 64)
    assert module.verify_controller_coverage(store=captured, directory=destination,
        expected_manifest_sha256=result['manifest_sha256'], runtime_sha256='c' * 64) == result
    assert len(calls) == 2
    with pytest.raises(ValueError, match='coverage admission blocked'):
        module.require_controller_coverage(store=captured, launch_output=tmp_path / 'launch',
            launch_manifest_sha256='b' * 64)
    path = destination / 'coverage.json'
    path.chmod(0o600)
    path.write_bytes(_canonical({**report, 'controller_coverage_admitted': True}))
    path.chmod(0o400)
    marker = destination / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(module._manifest(destination, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError, match='semantic replay'):
        module.verify_controller_coverage(store=captured, directory=destination,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256='c' * 64)
    def failed_upstream(**kwargs): raise ValueError('upstream unavailable')
    monkeypatch.setattr(module, 'inspect_controller_coverage', failed_upstream)
    with pytest.raises(ValueError, match='upstream unavailable'):
        module.verify_controller_coverage(store=captured, directory=destination,
            expected_manifest_sha256=hashlib.sha256(marker.read_bytes()).hexdigest(), runtime_sha256='c' * 64)
    with pytest.raises(ValueError, match='upstream unavailable'):
        module.require_controller_coverage(store=captured, launch_output=tmp_path / 'launch',
            launch_manifest_sha256='b' * 64)
