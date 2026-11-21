"""One isolated collector-to-segment reader; no archive or workload interface."""
from __future__ import annotations

import argparse
import base64
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import signal
import stat
import sys
import threading
import time
import uuid

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01
from .checkpoint_mount_observation import ARTIFACT, CheckpointMountRecorder, decode_policy
from .network_dns_dynamic_capture import DNS_DYNAMIC_RECORD_BYTES
from .network_socket_record_decoder import socket_record_bytes
from .observer_collector_stream import CollectorStream
from .observer_pipe_buffer import DEFAULT_PREFETCH_BYTES
from .observer_segment_storage import MAX_RECORD, SegmentStore, SegmentWriter
from .observer_storage_io import read_bytes, write_new
from .schemas.filesystem_sensor_records import FilesystemSensorContext
from .schemas.network_sensor_records import NetworkSensorContext
from .schemas.process_sensor_records import ProcessSensorContext
from .schemas.trusted_successful_exec import TrustedSuccessfulExecContext
from .storage.jsonl_filesystem_sensor_records import decode_filesystem_sensor_record
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_record_line
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_record
from .slurm_observer_service import _canonical, _directory

READY = b'ambit-observer-recording-ready-v0.1\n'
CHANNELS = ('process', 'success', 'filesystem', 'network-dns', 'network-connect', 'network-transfer')


def decode_configuration(payload: bytes) -> dict:
    config = json.loads(payload)
    keys = {'schema_version', 'channel', 'session_id', 'expectation', 'metadata', 'source_directory',
        'spool', 'segment_bytes', 'segment_seconds', 'minimum_free_bytes', 'readiness_seconds'}
    expected_keys = {'source_host', 'boot_id', 'cluster_name', 'collector_pid', 'collector_sha256',
        'target_cgroup_id', 'target_cgroup_path', 'producer_instance_id', 'bpf_sha256', 'capture_profile_sha256'}
    if (not isinstance(config, dict) or not keys <= set(config) <= keys | {'checkpoint_mount'}
            or _canonical(config) != payload
            or config['schema_version'] != 'ambit.observer-recording-configuration/v0.1'
            or config['channel'] not in CHANNELS or not isinstance(config['expectation'], dict)
            or set(config['expectation']) != expected_keys
            or not isinstance(config['session_id'], str)
            or re.fullmatch('[A-Za-z0-9][A-Za-z0-9._-]{0,69}', config['session_id']) is None):
        raise ValueError('invalid observer recording configuration')
    if 'checkpoint_mount' in config:
        if config['channel'] != 'filesystem':
            raise ValueError('checkpoint mount observation requires the filesystem stream')
        decode_policy(config['checkpoint_mount'])
    for name in ('source_directory', 'spool'):
        path = config[name]
        if (not isinstance(path, str) or not path.startswith('/') or path == '/'
                or str(Path(path)) != path or '..' in Path(path).parts or '\0' in path):
            raise ValueError('invalid recording directory')
    for name, minimum, maximum in (('segment_bytes', 32, 2**30), ('minimum_free_bytes', 0, 2**63-1)):
        if type(config[name]) is not int or not minimum <= config[name] <= maximum:
            raise ValueError('invalid recording size bound')
    for name, lower, upper in (('segment_seconds', .001, 3600), ('readiness_seconds', .001, 60)):
        value = config[name]
        if type(value) not in (float, int) or not math.isfinite(value) or not lower <= value <= upper:
            raise ValueError('invalid recording timing')
    wanted = {} if config['channel'] in ('process', 'success') else {'context.jsonl': None}
    if config['channel'] == 'filesystem':
        wanted['runtime-provenance.json'] = None
    if not isinstance(config['metadata'], dict) or set(config['metadata']) != set(wanted):
        raise ValueError('recording native metadata selection disagrees')
    for pin in config['metadata'].values():
        if not isinstance(pin, str) or not re.fullmatch('[0-9a-f]{64}', pin):
            raise ValueError('invalid native metadata pin')
    expected = config['expectation']
    for name in ('collector_pid', 'target_cgroup_id'):
        if type(expected[name]) is not int or not 1 <= expected[name] < 2**64:
            raise ValueError('invalid expected native numeric identity')
    for name in ('collector_sha256', 'bpf_sha256', 'capture_profile_sha256'):
        if not isinstance(expected[name], str) or not re.fullmatch('[0-9a-f]{64}', expected[name]):
            raise ValueError('invalid expected native artifact or capture profile pin')
    for name in ('source_host', 'cluster_name', 'target_cgroup_path'):
        if not isinstance(expected[name], str) or not expected[name] or '\0' in expected[name]:
            raise ValueError('invalid expected native context')
    if str(uuid.UUID(expected['boot_id'])) != expected['boot_id']:
        raise ValueError('invalid expected boot identity')
    if config['channel'] == 'success':
        if not isinstance(expected['producer_instance_id'], str) or not expected['producer_instance_id']:
            raise ValueError('missing expected successful-exec producer identity')
    elif expected['producer_instance_id'] is not None:
        raise ValueError('native producer identity must come from source context')
    return config


def source_bundle(config: dict, metadata: dict[str, bytes], initial_context: bytes,
                  *, trusted_uid: int, storage_generation_id: str | None = None) -> tuple[dict, bytes, str, int | None]:
    """Validate native context against the trusted owner's exact launch facts."""
    channel, expected = config['channel'], config['expectation']
    if channel == 'process':
        native = decode_process_sensor_record_line(initial_context)
        kind = ProcessSensorContext
    elif channel == 'success':
        native = decode_trusted_successful_exec_record(initial_context)
        kind = TrustedSuccessfulExecContext
    elif channel == 'filesystem':
        native = decode_filesystem_sensor_record(metadata['context.jsonl'])
        kind = FilesystemSensorContext
    else:
        native = decode_network_sensor_record(metadata['context.jsonl'])
        kind = NetworkSensorContext
    if not isinstance(native, kind):
        raise ValueError('recording source did not begin with its native context')
    if channel == 'success':
        identity = native.producer_instance_id
        if (native.source_host != expected['source_host'] or native.boot_id != expected['boot_id']
                or native.run_id != config['session_id'] or identity != expected['producer_instance_id']
                or native.target_cgroup_path != expected['target_cgroup_path']
                or native.target_cgroup_id != expected['target_cgroup_id']
                or native.scope_match != 'target_and_descendants'):
            raise ValueError('native successful-exec context disagrees with owned source')
    else:
        identity = native.sensor_instance_id
        if (native.node_name != expected['source_host'] or native.boot_id != expected['boot_id']
                or native.cluster_name != expected['cluster_name']
                or native.collector_pid != expected['collector_pid'] or native.collector_euid != trusted_uid
                or native.sensor_binary_sha256 != expected['collector_sha256']
                or native.target_cgroup_id != expected['target_cgroup_id']
                or native.target_cgroup_path != expected['target_cgroup_path']
                or native.scope_match.value != 'target_and_descendants'):
            raise ValueError('native sensor context disagrees with owned source')
    payload = _canonical(dict(schema_version='ambit.observer-storage-source/v0.1',
        configuration=config, native_context_base64=base64.b64encode(initial_context).decode(),
        native_metadata_base64={name: base64.b64encode(raw).decode() for name, raw in metadata.items()}))
    generation = str(uuid.uuid4()) if storage_generation_id is None else storage_generation_id
    if str(uuid.UUID(generation)) != generation:
        raise ValueError('invalid source storage generation')
    context = dict(source_host=expected['source_host'], boot_id=expected['boot_id'],
        producer_instance_id=identity, channel=channel, capture_session_id=config['session_id'],
        source_context_sha256=hashlib.sha256(payload).hexdigest(), storage_generation_id=generation)
    size = {'filesystem': FILESYSTEM_SENSOR_RECORD_BYTES_V01, 'network-dns': DNS_DYNAMIC_RECORD_BYTES}.get(channel)
    if channel in ('network-connect', 'network-transfer'):
        size = socket_record_bytes(native)
    return context, payload, 'jsonl' if size is None else 'fixed', size


def run_recording(config: dict, descriptor: int, ready_fd: int, *, trusted_uid: int,
                  stop: threading.Event, prefetch_bytes: int = DEFAULT_PREFETCH_BYTES) -> dict:
    if type(prefetch_bytes) is not int or prefetch_bytes not in (0, DEFAULT_PREFETCH_BYTES):
        raise ValueError('invalid recording prefetch selection')
    directory = Path(config['source_directory'])
    directory_fd = _directory(directory, trusted_uid)
    os.close(directory_fd)
    for name in ('recording-report.json', 'recording-failure.json', 'recording-bootstrap-tail.bin', ARTIFACT):
        if os.path.lexists(directory / name):
            raise ValueError('refusing existing recording result')
    info = os.fstat(descriptor)
    if (not stat.S_ISFIFO(info.st_mode) or info.st_uid != trusted_uid or os.get_blocking(descriptor)):
        raise ValueError('recording requires an owned nonblocking input pipe')
    prefix = bytearray()
    writer = None
    stream = None
    try:
        metadata = {}
        for name, pin in config['metadata'].items():
            metadata[name] = read_bytes(directory / name, trusted_uid, MAX_RECORD)
            if hashlib.sha256(metadata[name]).hexdigest() != pin:
                raise ValueError('recording native metadata changed')
        initial = b''
        if config['channel'] in ('process', 'success'):
            deadline = time.monotonic() + config['readiness_seconds']
            while b'\n' not in prefix:
                if stop.is_set() or time.monotonic() >= deadline:
                    raise ValueError('native context prefix unavailable before recording readiness')
                if not select.select([descriptor], [], [], .02)[0]:
                    continue
                block = os.read(descriptor, 65536)
                if not block:
                    raise ValueError('native context prefix ended before context')
                prefix.extend(block)
                if len(prefix) > MAX_RECORD + 65536:
                    raise ValueError('native context prefix exceeds bound')
            initial = bytes(prefix[:prefix.index(b'\n') + 1])
        context, bundle, encoding, size = source_bundle(config, metadata, initial, trusted_uid=trusted_uid)
        store = SegmentStore(Path(config['spool']), trusted_uid=trusted_uid)
        space = os.statvfs(store.root)
        if space.f_bavail * space.f_frsize <= config['minimum_free_bytes']:
            raise ValueError('physical local storage reserve reached before recording')
        writer = SegmentWriter(store, context, context_payload=bundle,
            segment_bytes=config['segment_bytes'], interval_seconds=config['segment_seconds'],
            asynchronous_publication=True)
        mount_recorder = (CheckpointMountRecorder(config['checkpoint_mount'], context)
                          if 'checkpoint_mount' in config else None)
        stream = CollectorStream(descriptor, writer, encoding=encoding, record_bytes=size,
            initial_bytes=bytes(prefix), prefetch_bytes=prefetch_bytes,
            observe_fixed_block=mount_recorder.ingest if mount_recorder is not None else None)
        prefix.clear()
        write_new(directory / 'recording-source.json', _canonical(dict(
            schema_version='ambit.observer-recording-source/v0.1', source_context=context,
            configuration_sha256=hashlib.sha256(_canonical(config)).hexdigest(), encoding=encoding,
            record_bytes=size, prefetch_capacity_bytes=prefetch_bytes, measurement_complete=False)))
        if os.write(ready_fd, READY) != len(READY):
            raise ValueError('short recording readiness write')
        os.close(ready_fd)
        ready_fd = -1
        last_space_check = time.monotonic()
        while not stop.is_set():
            result = stream.poll()
            if result['status'] == 'eof':
                if mount_recorder is not None:
                    write_new(directory / ARTIFACT, _canonical(mount_recorder.finish(writer.stream_id)))
                result['schema_version'] = 'ambit.observer-recording-report/v0.2'
                result['source_context'] = context
                result['prefetch_capacity_bytes'] = prefetch_bytes
                result['storage_terminal_sha256'] = hashlib.sha256(
                    read_bytes(writer.directory / 'terminal.json', trusted_uid)).hexdigest()
                write_new(directory / 'recording-report.json', _canonical(result))
                return result
            if time.monotonic() - last_space_check >= .25:
                space = os.statvfs(store.root)
                if space.f_bavail * space.f_frsize <= config['minimum_free_bytes']:
                    raise ValueError('physical local storage reserve reached during recording')
                last_space_check = time.monotonic()
            if result['status'] == 'idle':
                # Keep the existing housekeeping/stop bound but wake as soon
                # as data or EOF arrives instead of sleeping the full interval.
                stream.wait_readable(.005)
        raise ValueError('owned recording reader stopped before native EOF')
    except Exception as error:
        if prefix:
            write_new(directory / 'recording-bootstrap-tail.bin', bytes(prefix))
        write_new(directory / 'recording-failure.json', _canonical(dict(
            schema_version='ambit.observer-recording-failure/v0.1', channel=config['channel'],
            capture_session_id=config['session_id'], configuration_sha256=hashlib.sha256(_canonical(config)).hexdigest(),
            stream_id=writer.stream_id if writer is not None else None, native_channel_clean=None,
            error_type=type(error).__name__, detail=str(error)[:512], measurement_complete=False)))
        raise
    finally:
        try:
            if stream is not None:
                stream.abort()
            elif writer is not None and not writer.closed:
                writer.abort()
        finally:
            if ready_fd >= 0:
                os.close(ready_fd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-observer-recording-worker')
    parser.add_argument('--configuration', type=Path, required=True)
    parser.add_argument('--configuration-sha256', required=True)
    parser.add_argument('--record-fd', type=int, required=True)
    parser.add_argument('--ready-fd', type=int, required=True)
    parser.add_argument('--trusted-uid', type=int, default=0)
    parser.add_argument('--prefetch-bytes', type=int, choices=(0, DEFAULT_PREFETCH_BYTES),
        default=DEFAULT_PREFETCH_BYTES)
    args = parser.parse_args(argv)
    try:
        if args.trusted_uid != os.geteuid() or args.record_fd < 3 or args.ready_fd < 3:
            raise ValueError('recording worker owner or inherited descriptor disagrees')
        if (os.fstat(args.record_fd).st_dev, os.fstat(args.record_fd).st_ino) == (
                os.fstat(args.ready_fd).st_dev, os.fstat(args.ready_fd).st_ino):
            raise ValueError('recording and readiness pipes must differ')
        info = os.fstat(args.ready_fd)
        flags = fcntl.fcntl(args.ready_fd, fcntl.F_GETFL)
        if (not stat.S_ISFIFO(info.st_mode) or info.st_uid != args.trusted_uid
                or flags & os.O_ACCMODE != os.O_WRONLY or flags & os.O_NONBLOCK):
            raise ValueError('invalid owned recording readiness pipe')
        payload = read_bytes(args.configuration, args.trusted_uid, MAX_RECORD)
        if hashlib.sha256(payload).hexdigest() != args.configuration_sha256:
            raise ValueError('recording configuration pin disagrees')
        stop = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda _signum, _frame: stop.set())
        run_recording(decode_configuration(payload), args.record_fd, args.ready_fd,
            trusted_uid=args.trusted_uid, stop=stop, prefetch_bytes=args.prefetch_bytes)
        return 0
    except Exception as error:
        print(f'ambit-observer-recording-worker: {type(error).__name__}: {error}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
