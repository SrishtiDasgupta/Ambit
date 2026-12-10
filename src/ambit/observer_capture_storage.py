"""Observer-owned isolated recording readers and bounded transfer supervision."""
from __future__ import annotations

from collections.abc import Callable, Mapping
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from .observer_segment_storage import SegmentStore, FilesystemArchive
from .observer_delivery_worker import bind_delivery_destination, READY as DELIVERY_READY
from .observer_recording_worker import READY
from .observer_pipe_buffer import DEFAULT_PREFETCH_BYTES
from .observer_storage_io import read_bytes, write_new
from .slurm_observer_service import _canonical
from .process_channel_runtime_linux import _read_ready


def decode_recording_policy(value: dict) -> dict:
    """Explicit trusted-operator resources and filesystem handoff; never task input."""
    keys = {'schema_version', 'cpu_affinity', 'filesystem_output_mode', 'filesystem_prefetch_bytes'}
    if (not isinstance(value, dict) or not keys <= set(value) <= keys | {'checkpoint_mount'}
            or value['schema_version'] != 'ambit.observer-recording-policy/v0.1'
            or not isinstance(value['cpu_affinity'], list) or not value['cpu_affinity']
            or any(type(cpu) is not int or not 0 <= cpu <= 1048575 for cpu in value['cpu_affinity'])
            or value['cpu_affinity'] != sorted(set(value['cpu_affinity']))
            or value['filesystem_output_mode'] not in ('synchronous-v0.1', 'native-async-v0.1')
            or type(value['filesystem_prefetch_bytes']) is not int
            or value['filesystem_prefetch_bytes'] != (
                0 if value['filesystem_output_mode'] == 'native-async-v0.1' else DEFAULT_PREFETCH_BYTES)):
        raise ValueError('invalid operator recording policy')
    result = dict(value, cpu_affinity=list(value['cpu_affinity']))
    if 'checkpoint_mount' in result:
        from .checkpoint_mount_observation import decode_policy
        result['checkpoint_mount'] = decode_policy(result['checkpoint_mount'])
    return result


def decode_filesystem_queue_health(payload: bytes, *, events_written: int, ring_bytes: int = 262144) -> dict:
    """Retain native queue failures; clean here covers this handoff only."""
    prefix = b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 '
    lines = [line[len(prefix):] for line in payload.splitlines() if line.startswith(prefix)]
    if len(lines) != 1:
        raise ValueError('filesystem queue health requires exactly one native report')
    value = json.loads(lines[0])
    numeric = {'capacity_bytes', 'accepted_bytes', 'written_bytes', 'maximum_queued_bytes',
        'overflow_failures', 'write_failed', 'shutdown_timeouts', 'shutdown_milliseconds',
        'poll_wait_calls', 'poll_wait_nanoseconds', 'poll_clock_errors'}
    queue_capacity = (64 << 20) if ring_bytes in (64 << 20, 128 << 20) else (16 << 20)
    if (not isinstance(value, dict) or set(value) != numeric | {'schema_version', 'memory_bytes_are_durable'}
            or value['schema_version'] != 'ambit.filesystem-async-output/v0.1'
            or value['memory_bytes_are_durable'] is not False
            or any(type(value[key]) is not int or not 0 <= value[key] < 2**64 for key in numeric)
            or value['capacity_bytes'] != queue_capacity or value['shutdown_milliseconds'] != 5000
            or value['maximum_queued_bytes'] > min(value['capacity_bytes'], value['accepted_bytes'])
            or value['written_bytes'] > value['accepted_bytes'] or value['accepted_bytes'] % 672
            or value['write_failed'] not in (0, 1)
            or (value['write_failed'] == 0 and value['written_bytes'] != value['accepted_bytes'])
            or (value['shutdown_timeouts'] and value['write_failed'] == 0)
            or type(events_written) is not int or events_written < 0
            or value['written_bytes'] // 672 != events_written):
        raise ValueError('filesystem queue health counters disagree')
    clean = (all(value[key] == 0 for key in
        ('overflow_failures', 'write_failed', 'shutdown_timeouts', 'poll_clock_errors'))
        and value['written_bytes'] == events_written * 672)
    return dict(schema_version='ambit.observer-filesystem-output-health/v0.1', clean=clean,
        counters=value, memory_bytes_are_durable=False, measurement_complete=False)


def verify_filesystem_output_evidence(profile: dict, terminal: dict,
                                      payloads: Mapping[str, bytes]) -> dict | None:
    """Verify optional handoff evidence identically in reconstruction and audit."""
    selected = profile.get('recording_policy')
    recording = None if selected is None else decode_recording_policy(selected)
    stdout_name = 'filesystem/collector.stdout'
    health_name = 'filesystem/collector-output-health.json'
    if recording is not None and recording['filesystem_output_mode'] == 'native-async-v0.1':
        stdout = payloads[stdout_name]
        native = payloads['filesystem/collector-terminal.json']
        health = decode_filesystem_queue_health(stdout, events_written=json.loads(native)['events_written'],
                                               ring_bytes=profile.get('filesystem_ring_capacity_bytes', 262144))
        health.update(collector_stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                      collector_terminal_sha256=hashlib.sha256(native).hexdigest())
        if (json.loads(payloads[health_name]) != health or terminal.get('filesystem_output_health') != health
                or (not health['clean'] and terminal.get('capture_lifecycle_complete') is True)):
            raise ValueError('filesystem queue health replay disagrees')
        return health
    if recording is not None and stdout_name not in payloads:
        raise ValueError('filesystem output evidence is missing')
    if (health_name in payloads or terminal.get('filesystem_output_health') is not None
            or (stdout_name in payloads and any(line.startswith(b'AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01 ')
                for line in payloads[stdout_name].splitlines()))):
        raise ValueError('filesystem output mode replay disagrees')
    return None


def decode_storage_policy(value: dict) -> dict:
    keys = {'spool', 'archive', 'workers', 'segment_bytes', 'segment_seconds',
        'minimum_free_bytes', 'delivery_grace_seconds', 'worker_stop_seconds'}
    if not isinstance(value, dict) or set(value) - {"success_segment_seconds", "success_segment_bytes"} != keys:
        raise ValueError('invalid continuous observer storage policy')
    for name in ('spool', 'archive'):
        path = value[name]
        if (not isinstance(path, str) or not path.startswith('/') or path == '/'
                or str(Path(path)) != path or '..' in Path(path).parts or '\0' in path):
            raise ValueError('invalid observer storage path')
    spool, archive = Path(value['spool']), Path(value['archive'])
    if spool == archive or spool in archive.parents or archive in spool.parents:
        raise ValueError('spool and archive directory trees overlap')
    bounds = [('workers', 1, 8), ('segment_bytes', 32, 2**30),
              ('minimum_free_bytes', 0, 2**63-1), ('worker_stop_seconds', 1, 60)]
    if 'success_segment_bytes' in value:
        bounds.append(('success_segment_bytes', 32, 2**30))
    for name, lower, upper in bounds:
        if type(value[name]) is not int or not lower <= value[name] <= upper:
            raise ValueError('invalid observer storage bound')
    timing = [('segment_seconds', .001, 3600), ('delivery_grace_seconds', 0, 300)]
    if 'success_segment_seconds' in value:
        timing.append(('success_segment_seconds', .001, 3600))
    for name, lower, upper in timing:
        setting = value[name]
        if type(setting) not in (int, float) or not math.isfinite(setting) or not lower <= setting <= upper:
            raise ValueError('invalid observer storage timing')
    return dict(value)


def recording_segment_bytes(storage: dict, channel: str) -> int:
    if channel == 'success':
        return storage.get('success_segment_bytes', storage['segment_bytes'])
    return storage['segment_bytes']


def recording_segment_seconds(storage: dict, channel: str) -> float:
    """Preserve the common cadence unless the success stream has an explicit override."""
    if channel == 'success':
        return storage.get('success_segment_seconds', storage['segment_seconds'])
    return storage['segment_seconds']


def module_command(module: str) -> list[str]:
    # Works from both a source checkout and the complete immutable .pyz.
    root = str(Path(__file__).parents[2])
    bootstrap = 'import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name="__main__")'
    return [sys.executable, '-I', '-S', '-c', bootstrap, root, module]


def _spawn(command: list[str], directory: Path, name: str, *, pass_fds: tuple[int, ...] = ()) -> subprocess.Popen:
    with (directory / (name + '.stdout')).open('xb') as out, (directory / (name + '.stderr')).open('xb') as err:
        return subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
            pass_fds=pass_fds, close_fds=True, env={'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'})


def _stop_owned(handle: subprocess.Popen, seconds: float) -> dict:
    forced = False
    if handle.poll() is None:
        handle.terminate()
    try:
        code = handle.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        forced = True
        handle.kill()
        try:
            code = handle.wait(timeout=5)
        except subprocess.TimeoutExpired:
            return dict(returncode=None, forced=True, reap_timeout=True)
    return dict(returncode=code, forced=forced)


class CaptureStorage:
    """Only observer subprocess handles; no job, rank or workload control."""

    def __init__(self, profile: dict, destination: Path, binding: dict, *, trusted_uid: int,
                 defer_delivery_until_finish: bool = False,
                 prefetch_bytes: int = DEFAULT_PREFETCH_BYTES,
                 prefetch_by_channel: dict[str, int] | None = None) -> None:
        # Explicit administrative diagnostic option, never selected by a measured
        # workflow or production profile. Normal capture still starts immediately.
        if type(defer_delivery_until_finish) is not bool:
            raise ValueError('invalid delivery phase selection')
        if type(prefetch_bytes) is not int or prefetch_bytes not in (0, DEFAULT_PREFETCH_BYTES):
            raise ValueError('invalid recording prefetch selection')
        self.prefetch_bytes = prefetch_bytes
        if prefetch_by_channel is not None and (not isinstance(prefetch_by_channel, dict)
                or set(prefetch_by_channel) != {'filesystem'}
                or any(type(value) is not int or value not in (0, DEFAULT_PREFETCH_BYTES)
                       for value in prefetch_by_channel.values())):
            raise ValueError('invalid channel recording prefetch selection')
        self.prefetch_by_channel = dict(prefetch_by_channel or {})
        self.defer_delivery_until_finish = defer_delivery_until_finish
        self._delivery_started = False
        self.profile, self.destination, self.binding, self.uid = profile, destination, binding, trusted_uid
        self.policy = decode_storage_policy(profile['storage'])
        for path in (Path(self.policy['spool']), Path(self.policy['archive'])):
            if path == destination or path in destination.parents or destination in path.parents:
                raise ValueError('capture metadata and storage directory trees overlap')
        self.store = SegmentStore(Path(self.policy['spool']), trusted_uid=trusted_uid)
        # Set the boundary before any current reader registers, including when
        # workers are started after reader closure in a diagnostic capture.
        with self.store.connection() as db:
            self._previous_stream_position = db.execute('SELECT COALESCE(MAX(rowid),0) FROM streams').fetchone()[0]
        # Establish private custody/access before capture readiness. This is not
        # native NFS durability or throughput qualification.
        archive = FilesystemArchive(Path(self.policy['archive']), trusted_uid=trusted_uid)
        bind_delivery_destination(self.store, archive)
        self.workers = []
        self.readers = {}
        self.worker_commands = []
        self.reader_commands = {}
        self.reader_configurations = {}
        delivery = dict(schema_version='ambit.observer-delivery-configuration/v0.1',
            spool=self.policy['spool'], archive=self.policy['archive'], lease_seconds=60, poll_seconds=.05)
        raw = _canonical(delivery)
        path = destination / 'storage-delivery-configuration.json'
        write_new(path, raw)
        self._delivery_path = path
        self._delivery_sha256 = hashlib.sha256(raw).hexdigest()
        if not self.defer_delivery_until_finish:
            self._start_delivery()

    def _start_delivery(self) -> None:
        """Start owned workers exactly once; failed/uncertain startup is not retried."""
        if self._delivery_started:
            raise ValueError('delivery worker startup was already attempted')
        if self.defer_delivery_until_finish and (not self.readers
                or any(handle.poll() != 0 for handle in self.readers.values())):
            raise ValueError('deferred delivery requires successful local reader closure')
        if self.defer_delivery_until_finish:
            write_new(self.destination / 'storage-deferred-delivery-checkpoint.json', _canonical(dict(
                schema_version='ambit.observer-deferred-delivery-checkpoint/v0.1',
                event='delivery-start-request-after-local-closure',
                monotonic_nanoseconds=time.monotonic_ns(),
                recording_readers={name: dict(pid=handle.pid, returncode=handle.poll(),
                    recording_report_sha256=hashlib.sha256(read_bytes(
                        self.destination / name / 'recording-report.json', self.uid)).hexdigest())
                    for name, handle in self.readers.items()},
                measurement_complete=False)))
        self._delivery_started = True
        try:
            for index in range(self.policy['workers']):
                report = self.destination / f'delivery-{index}-report.json'
                command = module_command('src.ambit.observer_delivery_worker') + [
                    '--configuration', str(self._delivery_path), '--configuration-sha256', self._delivery_sha256,
                    '--report', str(report), '--trusted-uid', str(self.uid),
                    '--new-streams-after', str(self._previous_stream_position)]
                read_ready, write_ready = os.pipe()
                command += ['--ready-fd', str(write_ready)]
                try:
                    handle = _spawn(command, self.destination, f'delivery-{index}', pass_fds=(write_ready,))
                except BaseException:
                    os.close(read_ready)
                    raise
                finally:
                    os.close(write_ready)
                self.workers.append(handle)
                self.worker_commands.append(command)
                token = _read_ready(read_ready, self.profile['readiness_timeout_seconds'])
                if token != DELIVERY_READY or handle.poll() is not None:
                    raise ValueError('delivery worker initialization failed')
        except BaseException:
            for handle in self.workers:
                _stop_owned(handle, self.policy['worker_stop_seconds'])
            raise

    def start_reader(self, channel: str, descriptor: int, collector_pid: int,
                     *, progress_check: Callable[[], None]) -> None:
        from .slurm_observer_capture import _NETWORK, source_capture_scope
        profile, binding = self.profile, self.binding
        directory = self.destination / channel
        role = {'process': 'process_collector', 'success': 'successful_exec_collector',
            'filesystem': 'filesystem_collector'}.get(channel)
        if role is None:
            role = _NETWORK[channel][1] + '_collector'
        names = [] if channel in ('process', 'success') else ['context.jsonl']
        if channel == 'filesystem':
            names.append('runtime-provenance.json')
        metadata = {name: hashlib.sha256(read_bytes(directory / name, self.uid)).hexdigest() for name in names}
        target_path, target_id = source_capture_scope(profile, binding, channel)
        expectation = dict(source_host=binding['source_host'], boot_id=binding['boot_id'],
            cluster_name=profile['cluster_name'], collector_pid=collector_pid,
            collector_sha256=profile[role + '_sha256'], target_cgroup_id=target_id,
            bpf_sha256=profile[role.removesuffix('_collector') + '_bpf_sha256'],
            capture_profile_sha256=hashlib.sha256(_canonical(profile)).hexdigest(),
            target_cgroup_path=target_path,
            producer_instance_id=binding['producer_instance_id'] if channel == 'success' else None)
        config = dict(schema_version='ambit.observer-recording-configuration/v0.1', channel=channel,
            session_id=binding['session_id'], expectation=expectation, metadata=metadata,
            source_directory=str(directory), spool=self.policy['spool'],
            segment_bytes=recording_segment_bytes(self.policy, channel),
            segment_seconds=recording_segment_seconds(self.policy, channel),
            minimum_free_bytes=self.policy['minimum_free_bytes'],
            readiness_seconds=profile['readiness_timeout_seconds'])
        if channel == 'filesystem' and 'checkpoint_mount' in profile.get('recording_policy', {}):
            config['checkpoint_mount'] = profile['recording_policy']['checkpoint_mount']
        raw = _canonical(config)
        path = directory / 'recording-configuration.json'
        write_new(path, raw)
        read_ready, write_ready = os.pipe()
        try:
            command = module_command('src.ambit.observer_recording_worker') + [
                '--configuration', str(path), '--configuration-sha256', hashlib.sha256(raw).hexdigest(),
                '--record-fd', str(descriptor), '--ready-fd', str(write_ready), '--trusted-uid', str(self.uid)]
            prefetch_bytes = self.prefetch_by_channel.get(channel, self.prefetch_bytes)
            if prefetch_bytes != DEFAULT_PREFETCH_BYTES:
                command += ['--prefetch-bytes', str(prefetch_bytes)]
            self.readers[channel] = _spawn(command, directory, 'recording-owner', pass_fds=(descriptor, write_ready))
            self.reader_commands[channel] = command
            self.reader_configurations[channel] = hashlib.sha256(raw).hexdigest()
        except BaseException:
            os.close(read_ready)
            raise
        finally:
            os.close(write_ready)
        token = _read_ready(read_ready, profile['readiness_timeout_seconds'], progress_check=progress_check)
        if token != READY or self.readers[channel].poll() is not None:
            raise ValueError(channel + ' segmented recording readiness failed')

    def progress(self) -> dict:
        return dict(recording_readers={name: handle.poll() for name, handle in self.readers.items()},
            delivery_workers=[handle.poll() for handle in self.workers])

    def all_stopped(self) -> bool:
        return all(handle.poll() is not None for handle in (*self.workers, *self.readers.values()))

    def ready_snapshot(self) -> dict:
        """Trusted-owner launch facts; the operator rechecks live process ownership."""
        return dict(schema_version='ambit.slurm-observer-capture-ready/v0.1',
            capture_owner_pid=os.getpid(), binding_sha256=hashlib.sha256(_canonical(self.binding)).hexdigest(),
            profile_sha256=hashlib.sha256(_canonical(self.profile)).hexdigest(),
            recording_readers={channel: dict(pid=handle.pid, command=self.reader_commands[channel])
                for channel, handle in self.readers.items()},
            delivery_workers=[dict(pid=handle.pid, command=command)
                for handle, command in zip(self.workers, self.worker_commands)], measurement_complete=False)

    def _stop_delivery(self) -> list[dict]:
        # Signal all workers before waiting. A peer must not take new archive
        # work while the supervisor is waiting on a slow worker.
        deadline = time.monotonic() + self.policy['worker_stop_seconds']
        for handle in self.workers:
            if handle.poll() is None:
                handle.terminate()
        forced = [False] * len(self.workers)
        for index, handle in enumerate(self.workers):
            try:
                handle.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                forced[index] = True
                handle.kill()
        reap_deadline = time.monotonic() + 5
        results = []
        for index, handle in enumerate(self.workers):
            try:
                code = handle.wait(timeout=max(0, reap_deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                code = None
            acknowledged = False
            if code == 0 and not forced[index]:
                try:
                    report = json.loads(read_bytes(self.destination / f'delivery-{index}-report.json', self.uid))
                    acknowledged = (report.get('schema_version') == 'ambit.observer-delivery-worker-report/v0.1'
                        and report.get('status') == 'requested-stop' and report.get('shutdown_acknowledged') is True)
                except (OSError, ValueError, AttributeError):
                    pass
            results.append(dict(returncode=code, forced=forced[index], shutdown_acknowledged=acknowledged))
        return results

    def finish(self) -> dict:
        """After owned collectors stop, drain readers, then bound transfer grace."""
        readers = {}
        streams = {}
        worker_results = []
        errors = []
        try:
            for name, handle in self.readers.items():
                try:
                    code = handle.wait(timeout=self.profile['stop_timeout_seconds'])
                    result = dict(returncode=code, forced=False)
                except subprocess.TimeoutExpired:
                    result = _stop_owned(handle, self.policy['worker_stop_seconds'])
                    result['eof_timeout'] = True
                readers[name] = result
                directory = self.destination / name
                try:
                    source = json.loads(read_bytes(directory / 'recording-source.json', self.uid))
                    report = json.loads(read_bytes(directory / 'recording-report.json', self.uid))
                    if (source['schema_version'] != 'ambit.observer-recording-source/v0.1'
                            or report['schema_version'] != 'ambit.observer-recording-report/v0.2'
                            or source['configuration_sha256'] != self.reader_configurations[name]
                            or report['source_context'] != source['source_context']
                            or report['stream_id'] != hashlib.sha256(_canonical(report['source_context'])).hexdigest()
                            or report['status'] != 'eof' or report['measurement_complete'] is not False):
                        raise ValueError('segmented recording report/source binding disagrees')
                    rows = self.store.segments(report['stream_id'])
                    if report['storage_terminal_sha256'] != hashlib.sha256(read_bytes(
                            self.store.root / 'streams' / report['stream_id'] / 'terminal.json', self.uid)).hexdigest():
                        raise ValueError('segmented source closure pin disagrees')
                    if (sum(row['descriptor']['record_count'] for row in rows) != report['records_written']
                            or sum(row['descriptor']['bytes'] - 8 * row['descriptor']['record_count']
                                for row in rows) != report['bytes_read']
                            or report['pending_bytes'] != 0 or report['native_channel_clean'] is not None):
                        raise ValueError('segmented recording transport counts disagree')
                    streams[name] = report
                except Exception as error:
                    errors.append(dict(channel=name, error_type=type(error).__name__, detail=str(error)[:512]))
            if self.defer_delivery_until_finish and streams and not errors:
                # All local source reports, terminal pins and counts have been
                # checked above, and readers must have exited successfully.
                self._start_delivery()
            deadline = time.monotonic() + self.policy['delivery_grace_seconds']
            while streams and time.monotonic() < deadline:
                if all((self.store.root / 'streams' / report['stream_id'] / 'archive-terminal-receipt.json').is_file()
                        for report in streams.values()):
                    break
                if not any(handle.poll() is None for handle in self.workers):
                    break
                time.sleep(.02)
        finally:
            for handle in self.readers.values():
                if handle.poll() is None:
                    _stop_owned(handle, self.policy['worker_stop_seconds'])
            worker_results = self._stop_delivery()
        for index, result in enumerate(worker_results):
            if not result['shutdown_acknowledged']:
                errors.append(dict(phase='delivery-worker-stop', worker=index,
                    error_type='DeliveryWorkerExit', detail=str(result)[:512]))
        receipts = {}
        for name, report in streams.items():
            marker = self.store.root / 'streams' / report['stream_id'] / 'archive-terminal-receipt.json'
            if os.path.lexists(marker):
                try:
                    pin = hashlib.sha256(read_bytes(marker.parent / 'terminal.json', self.uid)).hexdigest()
                    expected = dict(schema_version='ambit.observer-archive-terminal-receipt/v0.1',
                        stream_id=report['stream_id'], archive_root=self.policy['archive'],
                        terminal_sha256=pin, measurement_complete=False)
                    if read_bytes(marker, self.uid) != _canonical(expected):
                        raise ValueError('archive terminal receipt disagrees with closed source')
                    receipts[name] = expected
                except Exception as error:
                    errors.append(dict(channel=name, error_type=type(error).__name__, detail=str(error)[:512]))
        if not self.all_stopped():
            raise ValueError('owned storage process could not be reaped; capture metadata stays unpublished')
        result = dict(schema_version='ambit.observer-capture-storage/v0.1',
            recording_readers=readers, delivery_workers=worker_results, streams=streams,
            archive_terminal_receipts=receipts, backlog=self.store.status(), backlog_scope='entire-local-ledger', errors=errors,
            archive_publication_complete_for_closed_streams=bool(streams and len(receipts) == len(streams)),
            measurement_complete=False)
        write_new(self.destination / 'storage-report.json', _canonical(result))
        return result
