"""Enrollment-bound runtime context; snapshot facts never prove interval absence.

The current producer observes namespace/root identities and the existing bounded
accelerator interface inventory only when observer and subject share a mount/root
view. It neither enters foreign namespaces nor probes device access or use.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from typing import Callable, Iterator

from .controller_capture import ControllerCaptureStore, ControllerProcessObservation, _canonical, _credentials, _subject
from .controller_capture_linux import observe_controller_process
from .controller_process_capture import _manifest
from .controller_process_projection import _digest
from .device_accelerator_linux import AcceleratorDeviceCandidate, AcceleratorCandidateDisposition, observe_accelerator_device_candidates
from .host_clock import HostClockSource, read_host_clock_ns
from .schemas.device_accelerator import VisibleAcceleratorInterface

SCHEMA = 'ambit.controller-runtime-context/v0.1'
_BINDING = 'ambit.controller-runtime-context-input/v0.1'
_SAMPLING = 'ambit.controller-runtime-context-sampling/v0.1'
_NAMESPACES = ('mnt', 'user', 'pid', 'net')
_FILES = {'source-binding.json', 'enrollment.json', 'sampling.json', 'summary.json', 'SHA256SUMS'}
_DEVICE_FIELDS = {'interface', 'major', 'minor', 'driver', 'pci_vendor_id', 'pci_device_id', 'disposition', 'reason_code'}


class ControllerRuntimeContextBackend:
    """Trusted Linux observations; tests supply an explicit backend at this boundary."""

    def observe(self, pid: int) -> ControllerProcessObservation:
        return observe_controller_process(pid=pid)

    def observer(self) -> ControllerProcessObservation:
        return self.observe(os.getpid())

    def now(self) -> int:
        return read_host_clock_ns(HostClockSource.BOOTTIME)

    @contextmanager
    def hold_context(self, pid: int) -> Iterator[Callable[[], dict]]:
        if sys.platform != 'linux' or os.geteuid() != 0:
            raise ValueError('runtime context requires trusted Linux observation')
        descriptors: list[int] = []

        def identity(path: Path, *, root: bool = False) -> dict[str, int]:
            # These are deliberate procfs kernel links. Retain open handles until
            # both observations finish, preventing namespace inode reuse.
            flags = (os.O_PATH | os.O_DIRECTORY) if root else os.O_RDONLY
            fd = os.open(path, flags | os.O_CLOEXEC)
            descriptors.append(fd)
            value = os.fstat(fd)
            if (root and not stat.S_ISDIR(value.st_mode)) or value.st_ino < 1:
                raise ValueError('runtime namespace/root handle is invalid')
            return {'device': value.st_dev, 'inode': value.st_ino}

        def read() -> dict:
            result = {}
            for role, selected in (('subject', pid), ('observer', os.getpid())):
                process = Path('/proc') / str(selected)
                result[role] = {name: identity(process / 'ns' / name) for name in _NAMESPACES}
                result[role]['root'] = identity(process / 'root', root=True)
            return result

        try:
            yield read
        finally:
            for fd in descriptors:
                os.close(fd)

    def devices(self) -> list[dict]:
        values = [dict(interface=item.interface.value, major=item.major, minor=item.minor,
                       driver=item.driver, pci_vendor_id=item.pci_vendor_id, pci_device_id=item.pci_device_id,
                       disposition=item.disposition.value, reason_code=item.reason_code)
                  for item in observe_accelerator_device_candidates()]
        return sorted(values, key=_canonical)


def _json(store: ControllerCaptureStore, path: Path) -> dict:
    payload = store._read(path)
    value = json.loads(payload)
    if not isinstance(value, dict) or _canonical(value) != payload:
        raise ValueError('runtime context source is not canonical')
    return value


def _sources(store: ControllerCaptureStore, run_id: str, runtime_sha256: str) -> tuple[dict, bytes]:
    _digest(runtime_sha256)
    _digest(store.runtime_sha256)
    state, _records = store._load(run_id)
    _digest(state.enrollment['launch_plan_sha256'])
    enrollment = _canonical(state.enrollment)
    return dict(schema_version=_BINDING, run_id=run_id,
                plan_sha256=state.enrollment['plan_sha256'],
                launch_plan_sha256=state.enrollment['launch_plan_sha256'],
                enrollment_sha256=hashlib.sha256(enrollment).hexdigest(),
                enrollment_runtime_sha256=store.runtime_sha256,
                snapshot_runtime_sha256=runtime_sha256), enrollment


def _same_subject(expected: ControllerProcessObservation, before: ControllerProcessObservation,
                  after: ControllerProcessObservation) -> None:
    if (expected.identity_key != before.identity_key or before.identity_key != after.identity_key
            or before.executable_sha256 != after.executable_sha256
            or _credentials(before.proc_status, 'Gid') != _credentials(after.proc_status, 'Gid')):
        raise ValueError('runtime context subject changed or disagrees')


def _validate_view(value: object) -> None:
    if not isinstance(value, dict) or set(value) != {'subject', 'observer'}:
        raise ValueError('runtime context views are invalid')
    for view in value.values():
        if not isinstance(view, dict) or set(view) != {*_NAMESPACES, 'root'}:
            raise ValueError('runtime namespace inventory is invalid')
        for identity in view.values():
            if (not isinstance(identity, dict) or set(identity) != {'device', 'inode'}
                    or type(identity['device']) is not int or identity['device'] < 0
                    or type(identity['inode']) is not int or identity['inode'] < 1):
                raise ValueError('runtime namespace identity is invalid')


def _shared_view(value: dict) -> bool:
    return all(value['subject'][name] == value['observer'][name] for name in ('mnt', 'root'))


def _devices(value: object) -> list[AcceleratorDeviceCandidate]:
    if not isinstance(value, list) or len(value) > 4096:
        raise ValueError('runtime device inventory is invalid')
    decoded = []
    for item in value:
        if not isinstance(item, dict) or set(item) != _DEVICE_FIELDS:
            raise ValueError('runtime device fields are invalid')
        decoded.append(AcceleratorDeviceCandidate(
            interface=VisibleAcceleratorInterface(item['interface']), major=item['major'], minor=item['minor'],
            driver=item['driver'], pci_vendor_id=item['pci_vendor_id'], pci_device_id=item['pci_device_id'],
            disposition=AcceleratorCandidateDisposition(item['disposition']), reason_code=item['reason_code']))
    encoded = [_canonical(item) for item in value]
    if encoded != sorted(set(encoded)):
        raise ValueError('runtime device order or multiplicity is invalid')
    return decoded


def _derive(store: ControllerCaptureStore, directory: Path, runtime_sha256: str) -> dict:
    binding = _json(store, directory / 'source-binding.json')
    if not isinstance(binding.get('run_id'), str):
        raise ValueError('runtime context run binding is invalid')
    expected, enrollment = _sources(store, binding.get('run_id'), runtime_sha256)
    if binding != expected or store._read(directory / 'enrollment.json') != enrollment:
        raise ValueError('runtime context enrollment or producer binding disagrees')
    enrolled = json.loads(enrollment)
    proof = _json(store, directory / 'sampling.json')
    fields = {'schema_version', 'clock_domain_id', 'started_ns', 'finished_ns',
              'subject_before', 'subject_after', 'observer_before', 'observer_after',
              'context_before', 'context_after', 'devices_before', 'devices_after'}
    if set(proof) != fields or proof['schema_version'] != _SAMPLING:
        raise ValueError('runtime context sampling fields disagree')
    before, after = _subject(proof['subject_before']), _subject(proof['subject_after'])
    observer, observer_after = _subject(proof['observer_before']), _subject(proof['observer_after'])
    _same_subject(_subject(enrolled['subject']), before, after)
    _same_subject(observer, observer, observer_after)
    if (observer.source_host != before.source_host or observer.boot_id != before.boot_id
            or proof['clock_domain_id'] != 'linux-boottime:' + before.boot_id
            or type(proof['started_ns']) is not int or type(proof['finished_ns']) is not int
            or not enrolled['observed_monotonic_ns'] <= proof['started_ns'] <= proof['finished_ns']):
        raise ValueError('runtime context host or observation interval disagrees')
    for key in ('context_before', 'context_after'):
        _validate_view(proof[key])
    if proof['context_before'] != proof['context_after'] or proof['devices_before'] != proof['devices_after']:
        raise ValueError('runtime context changed across bracket observations')
    views = proof['context_before']
    shared = _shared_view(views)
    devices = _devices(proof['devices_before']) if shared else []
    if not shared and (proof['devices_before'] is not None or proof['devices_after'] is not None):
        raise ValueError('runtime device inventory borrowed from a different namespace/root')
    count = sum(item.disposition is AcceleratorCandidateDisposition.ACCELERATOR for item in devices)
    plan = store.registry.load(binding['run_id'])
    return dict(schema_version=SCHEMA, run_id=plan.run_id, task_id=plan.task_id,
                source_host=before.source_host, clock_domain_id=proof['clock_domain_id'],
                controller_process_identity=before.process_identity,
                launch_plan_sha256=binding['launch_plan_sha256'],
                started_boottime_ns=proof['started_ns'], finished_boottime_ns=proof['finished_ns'],
                namespace_relation=('same-as-observer-at-snapshot' if views['subject'] == views['observer']
                                    else 'different-from-observer-at-snapshot'),
                device_inventory_scope='nvidia-numbered-character-amd-kfd-drm-render',
                device_candidate_count=len(devices) if shared else None,
                accelerator_candidate_count=count if shared else None,
                device_visibility=('unresolved-other-mount-or-root' if not shared else
                                   'observed-in-scanned-interfaces' if count else 'not-observed-in-scanned-interfaces'),
                coverage='enrolled-process-bracketed-runtime-context-snapshot',
                container_membership='not-established', container_launches='separate-evidence-required',
                device_access='not-established', device_use='not-established',
                continuous_coverage=False, descendant_coverage=False, not_applicable_established=False,
                unresolved_applicability=['apptainer', 'device-accelerator'],
                platform_qualified=False, full_workflow_qualified=False, verification='pass')


def capture_controller_runtime_context(*, store: ControllerCaptureStore, run_id: str,
        destination: Path, runtime_sha256: str,
        backend: ControllerRuntimeContextBackend | None = None) -> dict:
    """Retain bracketed facts; inconsistent reads leave an unsealed failure prefix."""
    binding, enrollment = _sources(store, run_id, runtime_sha256)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    backend = ControllerRuntimeContextBackend() if backend is None else backend
    enrolled = _subject(json.loads(enrollment)['subject'])
    destination.mkdir(mode=0o700)
    try:
        store._write(destination / 'source-binding.json', _canonical(binding))
        store._write(destination / 'enrollment.json', enrollment)
        start = backend.now()
        before, observer = backend.observe(enrolled.pid), backend.observer()
        _same_subject(enrolled, before, before)
        with backend.hold_context(enrolled.pid) as read:
            context_before = read()
            _validate_view(context_before)
            devices_before = backend.devices() if _shared_view(context_before) else None
            devices_after = backend.devices() if _shared_view(context_before) else None
            context_after = read()
            after, observer_after = backend.observe(enrolled.pid), backend.observer()
        finish = backend.now()
        proof = dict(schema_version=_SAMPLING, clock_domain_id='linux-boottime:' + before.boot_id,
                     started_ns=start, finished_ns=finish, subject_before=before.document(), subject_after=after.document(),
                     observer_before=observer.document(), observer_after=observer_after.document(),
                     context_before=context_before, context_after=context_after,
                     devices_before=devices_before, devices_after=devices_after)
        store._write(destination / 'sampling.json', _canonical(proof))
        original = _manifest(destination, store.trusted_uid)
        report = _derive(store, destination, runtime_sha256)
        if original != _manifest(destination, store.trusted_uid):
            raise ValueError('runtime context changed during replay')
        store._write(destination / 'summary.json', _canonical(report))
        marker = _manifest(destination, store.trusted_uid)
        store._write(destination / 'SHA256SUMS', marker)
        store._sync_directories(destination, destination.parent)
        return {**report, 'manifest_sha256': hashlib.sha256(marker).hexdigest()}
    except Exception:
        if not (destination / 'SHA256SUMS').exists():
            store._write(destination / 'failure.json', _canonical({'failure_code': 'runtime-context-incomplete'}))
            store._sync_directories(destination, destination.parent)
        raise


def verify_controller_runtime_context(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict:
    """Replay sealed facts and their interpretation without reading live processes."""
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES:
        raise ValueError('runtime context source inventory is incomplete')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('runtime context manifest disagrees')
    report = _derive(store, directory, runtime_sha256)
    if store._read(directory / 'summary.json') != _canonical(report) or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('runtime context semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}


def verify_launch_runtime_context(*, store: ControllerCaptureStore, launch_output: Path,
        launch_result: dict, controller_finished_boottime_ns: int) -> dict:
    """Join a v0.7 launch to its independently replayed pre-release snapshot."""
    claimed = launch_result.get('runtime_context')
    if (launch_result.get('schema_version') != 'ambit.controller-launch-result/v0.7'
            or not isinstance(claimed, dict) or 'manifest_sha256' not in claimed):
        raise ValueError('launch runtime context receipt is missing or invalid')
    result = verify_controller_runtime_context(store=store, directory=launch_output / 'runtime-context',
        expected_manifest_sha256=claimed['manifest_sha256'], runtime_sha256=store.runtime_sha256)
    state, _ = store._load(result['run_id'])
    if (claimed != result or result['run_id'] != launch_result.get('run_id')
            or state.subject.pid != launch_result.get('pid')
            or result['launch_plan_sha256'] != launch_result.get('launch_plan_sha256')
            or type(controller_finished_boottime_ns) is not int
            or result['finished_boottime_ns'] > controller_finished_boottime_ns):
        raise ValueError('launch runtime context identity, receipt or interval disagrees')
    return result
