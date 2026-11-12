from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import os

import pytest

from src.ambit import controller_runtime_context as context
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest
from tests.ambit.test_controller_capture import store, subject


def view():
    return {key: {'device': 4, 'inode': index}
            for index, key in enumerate(('mnt', 'user', 'pid', 'net', 'root'), 1)}


class Backend:
    def __init__(self):
        self.observations = iter([subject(), subject()])
        self.observers = iter([subject(pid=100), subject(pid=100)])
        self.contexts = iter([{'subject': view(), 'observer': view()} for _ in range(2)])
        self.inventories = iter([[], []])
        self.clock = iter([100, 200])
        self.scans = 0

    def observe(self, pid):
        assert pid == 1234
        return next(self.observations)

    def observer(self):
        return next(self.observers)

    def now(self):
        return next(self.clock)

    @contextmanager
    def hold_context(self, pid):
        assert pid == 1234
        yield lambda: deepcopy(next(self.contexts))

    def devices(self):
        self.scans += 1
        return deepcopy(next(self.inventories))


def setup(tmp_path):
    tmp_path.chmod(0o700)
    captured, plan = store(tmp_path)
    captured.runtime_sha256 = 'd' * 64
    captured.enroll(run_id=plan.run_id, subject=subject(), requester_uid=os.getuid(),
                    launch_plan_sha256='a' * 64)
    backend = Backend()
    args = dict(store=captured, run_id=plan.run_id, destination=tmp_path / 'context',
                runtime_sha256='e' * 64, backend=backend)
    return captured, backend, args


def replay(captured, args, pin):
    return context.verify_controller_runtime_context(store=captured, directory=args['destination'],
        expected_manifest_sha256=pin, runtime_sha256='e' * 64)


def candidate():
    return dict(interface='nvidia-character', major=195, minor=0, driver=None,
                pci_vendor_id=None, pci_device_id=None, disposition='accelerator', reason_code=None)


@pytest.mark.parametrize('devices', [[], [candidate()]])
def test_context_replays_observation_without_inventing_access_use_or_container_absence(tmp_path, devices):
    captured, backend, args = setup(tmp_path)
    backend.inventories = iter([devices, devices])
    result = context.capture_controller_runtime_context(**args)
    assert replay(captured, args, result['manifest_sha256']) == result
    assert result['device_visibility'] == ('observed-in-scanned-interfaces' if devices else 'not-observed-in-scanned-interfaces')
    assert result['device_access'] == result['device_use'] == result['container_membership'] == 'not-established'
    assert result['namespace_relation'] == 'same-as-observer-at-snapshot'
    assert result['continuous_coverage'] is result['descendant_coverage'] is False
    assert result['full_workflow_qualified'] is result['not_applicable_established'] is False
    assert result['unresolved_applicability'] == ['apptainer', 'device-accelerator']
    assert backend.scans == 2


@pytest.mark.parametrize('different', ['mnt', 'root'])
def test_other_mount_namespace_is_retained_without_borrowing_observer_devices(tmp_path, different):
    captured, backend, args = setup(tmp_path)
    state = {'subject': view(), 'observer': view()}
    state['subject'][different]['inode'] = 888
    backend.contexts = iter([state, state])
    result = context.capture_controller_runtime_context(**args)
    assert result['device_visibility'] == 'unresolved-other-mount-or-root'
    assert result['namespace_relation'] == 'different-from-observer-at-snapshot'
    assert backend.scans == 0
    assert replay(captured, args, result['manifest_sha256']) == result


def test_noncompute_classification_retains_the_kernel_candidate(tmp_path):
    captured, backend, args = setup(tmp_path)
    device = dict(interface='drm-render', major=226, minor=128, driver='virtio-pci',
        pci_vendor_id='0x1af4', pci_device_id='0x1050', disposition='excluded-non-compute',
        reason_code='virtio-display-device')
    backend.inventories = iter([[device], [device]])
    result = context.capture_controller_runtime_context(**args)
    assert result['device_candidate_count'] == 1 and result['accelerator_candidate_count'] == 0
    proof = json.loads((args['destination'] / 'sampling.json').read_bytes())
    assert proof['devices_before'] == [device]
    assert result['not_applicable_established'] is False
    assert replay(captured, args, result['manifest_sha256']) == result


@pytest.mark.parametrize('change', ['pid', 'boot', 'exec', 'namespace', 'root', 'observer', 'devices', 'clock', 'read-error'])
def test_changing_or_unreadable_context_has_no_success_manifest(tmp_path, change):
    _captured, backend, args = setup(tmp_path)
    if change == 'pid': backend.observations = iter([subject(), subject(pid=1235)])
    elif change == 'boot': backend.observations = iter([subject(), replace(subject(), boot_id='40a16cbe-0803-4d0f-ae2b-b21eb259787a')])
    elif change == 'exec': backend.observations = iter([subject(), replace(subject(), executable_sha256='f' * 64)])
    elif change == 'observer': backend.observers = iter([subject(pid=100), subject(pid=101)])
    elif change in ('namespace', 'root'):
        before = {'subject': view(), 'observer': view()}
        after = deepcopy(before)
        after['subject']['mnt' if change == 'namespace' else 'root']['inode'] = 888
        backend.contexts = iter([before, after])
    elif change == 'devices': backend.inventories = iter([[], [candidate()]])
    elif change == 'clock': backend.clock = iter([200, 100])
    else:
        def failed(): raise OSError('fixture read failure')
        backend.devices = failed
    with pytest.raises((ValueError, OSError)):
        context.capture_controller_runtime_context(**args)
    assert not (args['destination'] / 'SHA256SUMS').exists()
    assert (args['destination'] / 'failure.json').is_file()


@pytest.mark.parametrize('change', ['false-absence', 'foreign-subject', 'duplicate-device', 'invented-exclusion', 'missing-source'])
def test_resealed_claims_cannot_override_raw_context_and_enrollment(tmp_path, change):
    captured, _backend, args = setup(tmp_path)
    result = context.capture_controller_runtime_context(**args)
    root = args['destination']
    name = 'summary.json' if change == 'false-absence' else 'sampling.json'
    path = root / name
    value = json.loads(path.read_bytes())
    if change == 'false-absence': value['not_applicable_established'] = True
    elif change == 'foreign-subject': value['subject_before'] = subject(pid=1235).document()
    elif change == 'duplicate-device': value['devices_before'] = value['devices_after'] = [candidate(), candidate()]
    elif change == 'invented-exclusion':
        device = {**candidate(), 'disposition': 'excluded-non-compute', 'reason_code': 'operator-exemption'}
        value['devices_before'] = value['devices_after'] = [device]
    else: del value['context_after']
    path.chmod(0o600)
    path.write_bytes(_canonical(value))
    path.chmod(0o400)
    marker = root / 'SHA256SUMS'
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    with pytest.raises(ValueError):
        replay(captured, args, hashlib.sha256(marker.read_bytes()).hexdigest())


def test_replay_requires_exact_pin_and_never_reads_live_procfs(tmp_path):
    captured, backend, args = setup(tmp_path)
    result = context.capture_controller_runtime_context(**args)
    # Backend iterators have been exhausted; replay only consumes retained sources.
    before = {p: p.stat().st_mtime_ns for p in args['destination'].iterdir()}
    assert replay(captured, args, result['manifest_sha256']) == result
    assert before == {p: p.stat().st_mtime_ns for p in args['destination'].iterdir()}
    with pytest.raises(ValueError, match='manifest'):
        replay(captured, args, 'f' * 64)
    with pytest.raises(FileExistsError):
        context.capture_controller_runtime_context(**args)


@pytest.mark.parametrize('change', [None, 'run', 'launch', 'receipt', 'late', 'missing'])
def test_launch_replay_binds_context_to_its_exact_launch_and_lifetime(tmp_path, change):
    captured, _backend, args = setup(tmp_path)
    # A launch uses the same pinned runtime for capture and replay.
    args['runtime_sha256'] = captured.runtime_sha256
    args['destination'] = tmp_path / 'runtime-context'
    result = context.capture_controller_runtime_context(**args)
    launch = dict(schema_version='ambit.controller-launch-result/v0.7', run_id=args['run_id'],
                  pid=1234, launch_plan_sha256='a' * 64, runtime_context=result)
    if change == 'run': launch['run_id'] = 'other-run'
    elif change == 'launch': launch['launch_plan_sha256'] = 'f' * 64
    elif change == 'receipt': launch['runtime_context'] = {**result, 'not_applicable_established': True}
    elif change == 'missing': del launch['runtime_context']
    arguments = dict(store=captured, launch_output=tmp_path, launch_result=launch,
                     controller_finished_boottime_ns=199 if change == 'late' else 300)
    if change is None:
        assert context.verify_launch_runtime_context(**arguments) == result
    else:
        with pytest.raises(ValueError):
            context.verify_launch_runtime_context(**arguments)


@pytest.mark.parametrize('change', [None, 'drop-context', 'claim-absence'])
def test_coverage_replays_real_context_and_keeps_applicability_blockers(tmp_path, monkeypatch, change):
    from src.ambit import controller_coverage as coverage
    from tests.ambit.test_controller_credential_lifecycle import fixture, record, finish
    captured, plan, output, args = fixture(tmp_path, monkeypatch)
    backend = Backend()
    backend.clock = iter([11, 12])
    snapshot = context.capture_controller_runtime_context(store=captured, run_id=plan.run_id,
        destination=output / 'runtime-context', runtime_sha256=captured.runtime_sha256, backend=backend)
    record(captured, plan, args, terminal=True)
    credentials = finish(captured, plan, output, args)
    # This is an adapter test: actual context/credential replay, fixed receipts
    # for channels whose native replay has its own independent tests.
    receipts = {}
    for role in ('process', 'filesystem', 'executable', 'network'):
        root = output / (role + '-capture')
        root.mkdir(mode=0o700)
        captured._write(root / 'SHA256SUMS', (role + '-fixture\n').encode())
        item = dict(run_id=plan.run_id, task_id=plan.task_id, source_host=subject().source_host,
            clock_domain_id='linux-boottime:' + subject().boot_id,
            manifest_sha256=hashlib.sha256((root / 'SHA256SUMS').read_bytes()).hexdigest())
        item[role + '_channel_clean'] = True
        receipts[role] = item
    receipts['process'].update(controller_process_identity=subject().process_identity,
                               controller_finished_boottime_ns=10000)
    receipts['executable'].update(process_capture_manifest_sha256=receipts['process']['manifest_sha256'],
                                 unresolved_executable_count=0, successful_exec_observation_count=1)
    receipts['network'].update(launch_plan_sha256=args['launch_plan_sha256'], channel={'event_count': 0})
    for role, item in receipts.items():
        monkeypatch.setattr(coverage, 'verify_controller_' + role + '_capture', lambda _item=item, **kwargs: _item)
    captured._write(output / 'process-capture/launch-source.json', _canonical({
        'schema_version': 'ambit.controller-process-launch-source/v0.1',
        'path': str(args['launch_plan']), 'sha256': args['launch_plan_sha256']}))
    report = dict(schema_version='ambit.controller-launch-result/v0.7', run_id=plan.run_id,
        pid=1234, process_returncode=0, launch_plan_sha256=args['launch_plan_sha256'],
        controller_capture=captured.verify(plan.run_id), credential_capture=credentials,
        runtime_context=snapshot, event_channels_clean=True, full_workflow_qualified=False,
        capture_scope='enrollment-proposals-controller-event-channels-and-request-boundary-credential-snapshots',
        **{role + '_capture': item for role, item in receipts.items()})
    if change == 'drop-context': del report['runtime_context']
    elif change == 'claim-absence': report['runtime_context'] = {**snapshot, 'not_applicable_established': True}
    captured._write(output / 'launch-result.json', _canonical(report))
    for name in ('stdout.raw', 'stderr.raw'): captured._write(output / name, b'')
    names = (*coverage._MEMBERS, 'runtime-context/SHA256SUMS')
    marker = b''.join(f'{hashlib.sha256((output / name).read_bytes()).hexdigest()}  {name}\n'.encode() for name in names)
    captured._write(output / 'SHA256SUMS', marker)
    options = dict(store=captured, launch_output=output, launch_manifest_sha256=hashlib.sha256(marker).hexdigest())
    if change is not None:
        with pytest.raises(ValueError, match='runtime context'):
            coverage.inspect_controller_coverage(**options)
        return
    result = coverage.inspect_controller_coverage(**options)
    assert result['schema_version'] == 'ambit.controller-coverage/v0.6'
    assert result['runtime_context'] == snapshot
    assert result['source_manifests']['runtime-context'] == snapshot['manifest_sha256']
    assert {'apptainer', 'device-accelerator'} <= set(result['admission_blockers'])
    assert result['controller_coverage_admitted'] is result['full_workflow_qualified'] is False
