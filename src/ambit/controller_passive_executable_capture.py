"""Owned successful-exec collector; no permission events or per-exec hashing.

The source records occurrences, bounded arguments and kernel object metadata.
Content digests and image membership are deliberately not established here.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import uuid
from dataclasses import dataclass
from typing import Protocol

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _artifacts, _binding, _manifest, verify_controller_process_capture
from .controller_native_execution import INPUT, _derive as derive_native
from .host_clock import HostClockSource, read_host_clock_ns
from .process_channel_capture_run import _read as read_stream
from .process_channel_runtime_linux import _read_ready
from .production_native_run_evidence import _file
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream

PROFILE = 'ambit.controller-executable-capture-profile/v0.3'
SCHEMA = 'ambit.controller-executable-capture/v0.2'
_ROLES = ('successful_exec_collector', 'successful_exec_bpf', 'cgroup_probe')
_FILES = {'profile.json', 'launch-source.json', 'binding.json', 'capture-interval.json',
          'native', 'executions.jsonl', 'unmatched-successful-execs.jsonl', 'summary.json', 'SHA256SUMS'}


def decode_passive_executable_profile(payload: bytes) -> dict[str, object]:
    value = json.loads(payload)
    fields = {'schema_version', 'ring_capacity_bytes', 'poll_milliseconds',
              'readiness_timeout_seconds', 'stop_timeout_seconds'} | set(_ROLES) | {r + '_sha256' for r in _ROLES}
    if (not isinstance(value, dict) or set(value) != fields or _canonical(value) != payload
            or value.get('schema_version') != PROFILE):
        raise ValueError('live controller executable capture requires a passive v0.3 profile')
    for role in _ROLES:
        path, pin = value[role], value[role + '_sha256']
        if (not isinstance(path, str) or not Path(path).is_absolute() or str(Path(path)) != path
                or '..' in Path(path).parts or '\0' in path or not isinstance(pin, str)
                or re.fullmatch(r'[a-f0-9]{64}', pin) is None):
            raise ValueError('passive executable artifact declaration is invalid')
    if (type(value['ring_capacity_bytes']) is not int or value['ring_capacity_bytes'] != 4194304
            or type(value['poll_milliseconds']) is not int or value['poll_milliseconds'] != 10
            or any(type(value[k]) is not int or not 1 <= value[k] <= 3600
                   for k in ('readiness_timeout_seconds', 'stop_timeout_seconds'))):
        raise ValueError('passive executable operating point is invalid')
    return value


def check_artifacts(profile: dict[str, object], uid: int) -> None:
    _artifacts({'collector': profile['successful_exec_collector'],
                'collector_sha256': profile['successful_exec_collector_sha256'],
                'bpf_object': profile['successful_exec_bpf'],
                'bpf_object_sha256': profile['successful_exec_bpf_sha256'],
                'cgroup_probe': profile['cgroup_probe'], 'cgroup_probe_sha256': profile['cgroup_probe_sha256']}, uid)


def collector_command(profile: dict[str, object], context: dict[str, object], root: Path) -> list[str]:
    return [str(profile['successful_exec_collector']), '--bpf-object', str(profile['successful_exec_bpf']),
            '--run-id', str(context['run_id']), '--source-host', str(context['source_host']),
            '--boot-id', str(context['boot_id']), '--producer-instance-id', str(context['producer_instance_id']),
            '--target-cgroup', str(context['target_cgroup_path']), '--scope', 'descendants',
            '--ring-capacity-bytes', str(profile['ring_capacity_bytes']), '--poll-ms', str(profile['poll_milliseconds']),
            '--ready-fd', '0', '--output-directory', str(root),
            '--partial-name', 'successful-exec.jsonl.partial', '--final-name', 'successful-exec.jsonl']


class PassiveExecSystem(Protocol):
    def host_identity(self) -> tuple[str, str]: ...
    def boot_time_ns(self) -> int: ...
    def cgroup_id(self, path: Path) -> int: ...
    def start(self, command: list[str], root: Path, timeout: int) -> object: ...
    def alive_handle(self, handle: object) -> bool: ...
    def stop(self, handle: object, timeout: int) -> int: ...


class PassiveExecLinuxSystem:
    def __init__(self, probe: Path) -> None:
        self.probe = probe

    def host_identity(self) -> tuple[str, str]:
        return socket.gethostname(), Path('/proc/sys/kernel/random/boot_id').read_text(encoding='ascii').strip()

    def boot_time_ns(self) -> int:
        return read_host_clock_ns(HostClockSource.BOOTTIME)

    def cgroup_id(self, path: Path) -> int:
        result = subprocess.run([str(self.probe), '--cgroup', str(path)], stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=5, check=False)
        match = re.fullmatch(rb'ambit-cgroup-id-v0\.1 ([1-9][0-9]*)\n', result.stdout)
        if result.returncode or result.stderr or match is None or int(match[1]) > (1 << 64) - 1:
            raise ValueError('passive executable target cgroup identity is invalid')
        return int(match[1])

    def alive_handle(self, handle: subprocess.Popen) -> bool:
        return handle.poll() is None

    def start(self, command: list[str], root: Path, timeout: int) -> subprocess.Popen:
        read_fd, write_fd = os.pipe()
        process = None
        try:
            actual = list(command)
            actual[actual.index('--ready-fd') + 1] = str(write_fd)
            with (root / 'collector.stderr').open('xb') as stderr:
                process = subprocess.Popen(actual, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=stderr, pass_fds=(write_fd,), env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})
        except BaseException:
            os.close(read_fd)
            raise
        finally:
            os.close(write_fd)
        try:
            if _read_ready(read_fd, timeout) != b'ready\n' or process.poll() is not None:
                raise ValueError('passive executable collector readiness failed')
            return process
        except BaseException:
            # Only the owned collector, never the workload/cgroup, is stopped.
            self.stop(process, timeout)
            raise

    def stop(self, handle: subprocess.Popen, timeout: int) -> int:
        if handle.poll() is None:
            try:
                handle.send_signal(signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            return handle.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            handle.kill()
            handle.wait(timeout=timeout)
            raise ValueError('passive executable collector stop timed out')


def _source(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], str]:
    from .controller_executable_capture import _source as read_source
    return read_source(store, root)


def _expected_binding(store: ControllerCaptureStore, root: Path, context: dict[str, object]) -> dict[str, object]:
    launch, pin = _source(store, root)
    return {**_binding(store, launch['run_id'], profile_sha256=hashlib.sha256(store._read(root / 'profile.json')).hexdigest(),
                       target_cgroup=Path(launch['cgroup_directory']), target_cgroup_id=context['target_cgroup_id'],
                       launch_plan_sha256=pin),
            'schema_version': 'ambit.controller-passive-executable-binding/v0.1',
            'producer_instance_id': context['producer_instance_id']}


def _derive(store: ControllerCaptureStore, root: Path) -> tuple[dict[str, object], dict[str, bytes]]:
    launch, _ = _source(store, root)
    payload = store._read(root / 'profile.json')
    profile = decode_passive_executable_profile(payload)
    if (launch['schema_version'] != 'ambit.controller-launch-plan/v0.6'
            or root != Path(launch['output_directory']) / 'executable-capture'
            or hashlib.sha256(payload).hexdigest() != launch['executable_capture_profile_sha256']
            or store._read(Path(launch['executable_capture_profile'])) != payload):
        raise ValueError('passive executable frozen profile or output disagrees')
    check_artifacts(profile, store.trusted_uid)
    binding_payload = store._read(root / 'binding.json')
    binding = json.loads(binding_payload)
    if binding_payload != _canonical(_expected_binding(store, root, binding)):
        raise ValueError('passive executable enrollment binding disagrees')
    timing_payload = store._read(root / 'capture-interval.json')
    timing = json.loads(timing_payload)
    keys = ('started_boottime_ns', 'ready_observed_boottime_ns', 'controller_finished_boottime_ns',
            'stop_requested_boottime_ns', 'stop_completed_boottime_ns')
    if (set(timing) != {*keys, 'collector_exit_code'} or _canonical(timing) != timing_payload
            or type(timing['collector_exit_code']) is not int or timing['collector_exit_code'] != 0
            or any(type(timing[k]) is not int or timing[k] < 0 for k in keys)
            or not timing[keys[0]] <= timing[keys[1]] <= binding['enrolled_boottime_ns']
                <= binding['last_phase_boottime_ns'] <= timing[keys[2]] <= timing[keys[3]] <= timing[keys[4]]):
        raise ValueError('passive executable capture interval disagrees')
    native = root / 'native'
    if {p.name for p in native.iterdir()} != {'successful-exec.jsonl', 'collector.stderr'}:
        raise ValueError('passive executable native inventory disagrees')
    rows = decode_trusted_successful_exec_stream(read_stream(native / 'successful-exec.jsonl', 'passive successful exec'))
    ctx = rows[0]
    if (ctx.schema_version != 'ambit.trusted-successful-exec/v0.2' or ctx.run_id != binding['run_id']
            or ctx.source_host != binding['source_host'] or ctx.boot_id != binding['boot_id']
            or ctx.target_cgroup_id != binding['target_cgroup_id'] or ctx.target_cgroup_path != binding['target_cgroup_path']
            or ctx.scope_match != 'target_and_descendants' or ctx.producer_instance_id != binding['producer_instance_id']
            or any(not timing[keys[0]] <= r.boot_ns <= timing[keys[4]] for r in rows[1:-1])):
        raise ValueError('passive executable context or observation interval disagrees')
    process = root.parent / 'process-capture'
    process_pin = _file(process / 'SHA256SUMS')
    parent = verify_controller_process_capture(store=store, directory=process, expected_manifest_sha256=process_pin)
    if parent['controller_finished_boottime_ns'] != timing['controller_finished_boottime_ns']:
        raise ValueError('passive executable process completion disagrees')
    source = dict(schema_version=INPUT, producer_runtime_sha256=store.runtime_sha256, runtime_sha256=store.runtime_sha256,
        process_capture=str(process), process_manifest_sha256=process_pin,
        successful_exec_stream=str(native / 'successful-exec.jsonl'), successful_exec_sha256=_file(native / 'successful-exec.jsonl'))
    outputs, assessment = derive_native(store, source, store.runtime_sha256)
    report = {**assessment, 'schema_version': SCHEMA, 'profile_sha256': binding['profile_sha256'],
        'process_capture_manifest_sha256': process_pin, 'controller_finished_boottime_ns': timing['controller_finished_boottime_ns'],
        'executable_channel_clean': True, 'resolved_executable_count': 0,
        'unresolved_successful_exec_content_count': len(rows) - 2,
        'identity_binding_status': 'unresolved-content-identity-not-collected',
        'coverage': 'passive-successful-exec-occurrences-and-recorded-arguments',
        'permission_stream_required': False, 'verification': 'pass'}
    return report, {name: outputs[name] for name in ('executions.jsonl', 'unmatched-successful-execs.jsonl')}


def verify_controller_passive_executable_capture(*, store: ControllerCaptureStore, directory: Path,
                                               expected_manifest_sha256: str) -> dict[str, object]:
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != _FILES:
        raise ValueError('passive executable capture is not sealed')
    marker = store._read(directory / 'SHA256SUMS')
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError('passive executable manifest disagrees')
    report, outputs = _derive(store, directory)
    if (store._read(directory / 'summary.json') != _canonical(report)
            or any(store._read(directory / name) != value for name, value in outputs.items())
            or marker != _manifest(directory, store.trusted_uid)):
        raise ValueError('passive executable semantic replay disagrees')
    return {**report, 'manifest_sha256': expected_manifest_sha256}


@dataclass
class ControllerPassiveExecutableCaptureSession:
    store: ControllerCaptureStore
    root: Path
    profile: dict[str, object]
    context: dict[str, object]
    system: PassiveExecSystem
    handle: object
    started: int
    ready: int
    is_active: bool = True

    def require_live(self) -> None:
        if not self.is_active or not self.system.alive_handle(self.handle):
            raise ValueError('passive executable collector exited before finalization')

    def require_enrollment(self) -> None:
        self.require_live()
        binding = _expected_binding(self.store, self.root, self.context)
        if (any(binding[k] != self.context[k] for k in ('run_id', 'source_host', 'boot_id', 'target_cgroup_id', 'target_cgroup_path'))
                or not self.started <= self.ready <= binding['enrolled_boottime_ns']):
            raise ValueError('passive executable readiness or enrollment context disagrees')

    def stop(self, *, controller_finished_boottime_ns: int) -> dict[str, object]:
        self.require_enrollment()
        requested = self.system.boot_time_ns()
        code = self.system.stop(self.handle, self.profile['stop_timeout_seconds'])
        self.is_active = False
        completed = self.system.boot_time_ns()
        self.store._write(self.root / 'binding.json', _canonical(_expected_binding(self.store, self.root, self.context)))
        self.store._write(self.root / 'capture-interval.json', _canonical(dict(started_boottime_ns=self.started,
            ready_observed_boottime_ns=self.ready, controller_finished_boottime_ns=controller_finished_boottime_ns,
            stop_requested_boottime_ns=requested, stop_completed_boottime_ns=completed, collector_exit_code=code)))
        for p in (self.root / 'native').iterdir():
            p.chmod(0o400)
        report, outputs = _derive(self.store, self.root)
        for name, value in {**outputs, 'summary.json': _canonical(report)}.items():
            self.store._write(self.root / name, value)
        marker = _manifest(self.root, self.store.trusted_uid)
        self.store._write(self.root / 'SHA256SUMS', marker)
        self.store._sync_directories(self.root / 'native', self.root, self.root.parent)
        return verify_controller_passive_executable_capture(store=self.store, directory=self.root,
            expected_manifest_sha256=hashlib.sha256(marker).hexdigest())

    def abort(self, reason: str) -> None:
        if self.is_active:
            try:
                self.system.stop(self.handle, self.profile['stop_timeout_seconds'])
            finally:
                self.is_active = False


def activate_controller_passive_executable_capture(*, store: ControllerCaptureStore, run_id: str,
        profile_path: Path, profile_sha256: str, launch_plan_path: Path, launch_plan_sha256: str,
        target_cgroup: Path, target_cgroup_id: int, output_directory: Path,
        system: PassiveExecSystem | None = None) -> ControllerPassiveExecutableCaptureSession:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload, launch_payload = store._read(profile_path), store._read(launch_plan_path)
    if (store.runtime_sha256 is None or hashlib.sha256(payload).hexdigest() != profile_sha256
            or hashlib.sha256(launch_payload).hexdigest() != launch_plan_sha256):
        raise ValueError('passive executable profile or launch digest disagrees')
    profile = decode_passive_executable_profile(payload)
    launch = decode_controller_launch_plan(launch_payload)
    if (launch['schema_version'] != 'ambit.controller-launch-plan/v0.6' or launch['run_id'] != run_id
            or launch['executable_capture_profile'] != str(profile_path)
            or launch['executable_capture_profile_sha256'] != profile_sha256
            or launch['cgroup_directory'] != str(target_cgroup)
            or output_directory != Path(launch['output_directory']) / 'executable-capture'):
        raise ValueError('passive executable frozen launch or scope disagrees')
    check_artifacts(profile, store.trusted_uid)
    store.registry.load(run_id)
    backend = system if system is not None else PassiveExecLinuxSystem(Path(profile['cgroup_probe']))
    if type(target_cgroup_id) is not int or target_cgroup_id < 1 or backend.cgroup_id(target_cgroup) != target_cgroup_id:
        raise ValueError('passive executable target cgroup identity disagrees')
    host, boot = backend.host_identity()
    context = dict(run_id=run_id, source_host=host, boot_id=boot, target_cgroup_path=str(target_cgroup),
                   target_cgroup_id=target_cgroup_id, producer_instance_id=str(uuid.uuid4()))
    store._directory(output_directory.parent)
    output_directory.mkdir(mode=0o700)
    store._write(output_directory / 'profile.json', payload)
    store._write(output_directory / 'launch-source.json', _canonical(dict(
        schema_version='ambit.controller-executable-launch-source/v0.1', path=str(launch_plan_path), sha256=launch_plan_sha256)))
    native = output_directory / 'native'
    native.mkdir(mode=0o700)
    started = backend.boot_time_ns()
    handle = backend.start(collector_command(profile, context, native), native, profile['readiness_timeout_seconds'])
    try:
        session = ControllerPassiveExecutableCaptureSession(store, output_directory, profile, context, backend,
                                                            handle, started, backend.boot_time_ns())
        session.require_live()
        return session
    except BaseException:
        backend.stop(handle, profile['stop_timeout_seconds'])
        raise
