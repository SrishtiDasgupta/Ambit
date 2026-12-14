"""Verify and restore archived native bytes; never assert semantic trace quality.

Original capture metadata and raw archives remain immutable. Reconstruction is
streamed into a fresh partial directory, published only after all input and
source-binding checks pass. Moving a verified archive copy does not change its
native source identity or rewrite its original administrative archive namespace.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

from .checkpoint_mount_observation import (
    ARTIFACT as CHECKPOINT_MOUNTS, select_failed_open, verify_observation_source, verify_report,
)
from .network_socket_record_decoder import SOCKET_PATH_CONTEXT_SENSOR_VERSION
from .observer_recording_worker import decode_configuration, source_bundle
from .observer_segment_storage import FilesystemArchive, iter_archive_records
from .observer_storage_io import read_bytes, valid_digest, write_new
from .slurm_observer_capture import (
    CONTINUOUS_PROFILE, CONTINUOUS_SCHEMA, _NETWORK, _members, capture_channels, decode_capture_profile, source_capture_scope,
)
from .slurm_observer_service import _canonical, _directory
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .trusted_control_publication import _rename_noreplace


def _hash(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _manifest_members(root: Path, pin: str, uid: int) -> dict[str, str]:
    """Verify a sealed inventory; callers must also verify each member's bytes."""
    if not valid_digest(pin):
        raise ValueError('invalid capture manifest pin')
    manifest = read_bytes(root / 'SHA256SUMS', uid, 4 * 1024 * 1024)
    if stat.S_IMODE((root / 'SHA256SUMS').lstat().st_mode) != 0o400:
        raise ValueError('capture manifest is not sealed')
    if _hash(manifest) != pin:
        raise ValueError('capture manifest pin disagrees')
    expected = {}
    for line in manifest.decode('ascii').splitlines():
        match = re.fullmatch('([0-9a-f]{64})  (.+)', line)
        if match is None:
            raise ValueError('invalid capture manifest line')
        name = match[2]
        path = PurePosixPath(name)
        if (path.is_absolute() or str(path) != name or '..' in path.parts or '.' in path.parts
                or name == 'SHA256SUMS' or name in expected):
            raise ValueError('invalid or duplicate capture manifest member')
        expected[name] = match[1]
    actual = {p.relative_to(root).as_posix(): p for p in _members(root, uid)
        if p.name != 'SHA256SUMS' or p.parent != root}
    if set(actual) != set(expected):
        raise ValueError('capture manifest inventory disagrees')
    for name, path in actual.items():
        if stat.S_IMODE(path.lstat().st_mode) != 0o400:
            raise ValueError('capture metadata is not sealed')
    return expected


def _snapshot(root: Path, pin: str, uid: int) -> dict[str, bytes]:
    expected = _manifest_members(root, pin, uid)
    result = {}
    for name, digest in expected.items():
        path = root / name
        payload = read_bytes(path, uid)
        if _hash(payload) != digest:
            raise ValueError('capture metadata bytes disagree')
        result[name] = payload
    return result


def _json(payloads: dict[str, bytes], name: str) -> dict:
    value = json.loads(payloads[name])
    if not isinstance(value, dict):
        raise ValueError('capture metadata object required: ' + name)
    return value


def _source_config(payloads: dict[str, bytes], channel: str, profile: dict, binding: dict) -> tuple[dict, dict[str, bytes]]:
    raw = payloads[channel + '/recording-configuration.json']
    config = decode_configuration(raw)
    role = {'process': 'process_collector', 'success': 'successful_exec_collector',
        'filesystem': 'filesystem_collector'}.get(channel)
    if role is None:
        role = _NETWORK[channel][1] + '_collector'
    target_path, target_id = source_capture_scope(profile, binding, channel)
    expectation = dict(source_host=binding['source_host'], boot_id=binding['boot_id'],
        cluster_name=profile['cluster_name'], collector_pid=binding['collector_pids'][channel],
        collector_sha256=profile[role + '_sha256'], bpf_sha256=profile[role.removesuffix('_collector') + '_bpf_sha256'],
        capture_profile_sha256=_hash(_canonical(profile)), target_cgroup_id=target_id,
        target_cgroup_path=target_path,
        producer_instance_id=binding['producer_instance_id'] if channel == 'success' else None)
    from .observer_capture_storage import recording_segment_bytes, recording_segment_seconds

    if (_canonical(config['expectation']) != _canonical(expectation) or config['session_id'] != binding['session_id']
            or config['channel'] != channel or config['spool'] != profile['storage']['spool']
            or config['segment_bytes'] != recording_segment_bytes(profile['storage'], channel)
            or config['segment_seconds'] != recording_segment_seconds(profile['storage'], channel)
            or config['minimum_free_bytes'] != profile['storage']['minimum_free_bytes']):
        raise ValueError('capture source launch binding disagrees')
    declared_mount = profile.get('recording_policy', {}).get('checkpoint_mount') if channel == 'filesystem' else None
    if config.get('checkpoint_mount') != declared_mount:
        raise ValueError('capture checkpoint mount policy disagrees')
    metadata = {}
    for name, pin in config['metadata'].items():
        metadata[name] = payloads[channel + '/' + name]
        if _hash(metadata[name]) != pin:
            raise ValueError('native source metadata pin disagrees')
    if channel in _NETWORK:
        context = decode_network_sensor_record(metadata['context.jsonl'])
        enriched = channel != 'network-dns' and profile.get('unix_socket_path_context') is True
        if (context.sensor_version == SOCKET_PATH_CONTEXT_SENSOR_VERSION) != enriched:
            raise ValueError('network source record width disagrees with capture profile')
    source = _json(payloads, channel + '/recording-source.json')
    if (source.get('schema_version') != 'ambit.observer-recording-source/v0.1'
            or source.get('configuration_sha256') != _hash(raw)):
        raise ValueError('recording source/configuration binding disagrees')
    return config, metadata


def delivery_shutdown_only(terminal: dict, storage: dict, channels: set[str]) -> bool:
    """Identify a sealed capture whose only recorded error is worker shutdown."""
    errors = storage.get('errors')
    workers = storage.get('delivery_workers')
    readers = storage.get('recording_readers')
    if (terminal.get('storage') != storage or terminal.get('capture_lifecycle_complete') is not False
            or terminal.get('raw_sources_finalized') is not False or terminal.get('setup_ready') is not True
            or terminal.get('stop_reason') not in ('requested', 'observer-duration-limit')
            or terminal.get('errors') != [] or terminal.get('collector_failures') != {}
            or terminal.get('budget_exceeded') is not False
            or terminal.get('collector_exit_codes') != dict.fromkeys(channels, 0)
            or not isinstance(readers, dict) or set(readers) != channels
            or any(item != {'returncode': 0, 'forced': False} for item in readers.values())
            or not isinstance(workers, list) or not isinstance(errors, list) or not errors
            or any(not isinstance(item, dict) for item in workers + errors)):
        return False
    failed = {index for index, worker in enumerate(workers)
              if worker.get('returncode') != 0 or worker.get('forced') is not False
              or worker.get('shutdown_acknowledged', True) is not True}
    return (len(errors) == len(failed)
            and all(item.get('phase') == 'delivery-worker-stop'
                    and item.get('error_type') == 'DeliveryWorkerExit'
                    and type(item.get('worker')) is int for item in errors)
            and {item['worker'] for item in errors} == failed)


def materialize_capture(capture: Path, archive: FilesystemArchive, destination: Path, *,
                        expected_manifest_sha256: str, trusted_uid: int = 0, source_uid: int = 0,
                        recover_delivery_shutdown: bool = False) -> dict:
    """Restore ordered native files under a new name; this is byte replay only.

    trusted_uid governs current file custody. source_uid is the declared
    original collector owner (root for the Linux instrument), which need not
    equal the account holding an exported, verified replay copy.
    """
    if (type(trusted_uid) is not int or trusted_uid != os.geteuid() or archive.uid != trusted_uid
            or type(source_uid) is not int or source_uid < 0 or not destination.is_absolute()
            or '..' in destination.parts or destination.name in ('', '.', '..')):
        raise ValueError('invalid replay owner or destination')
    for source in (capture, archive.root):
        if destination == source or destination in source.parents or source in destination.parents:
            raise ValueError('replay must not modify an input directory tree')
    partial = destination.with_name(destination.name + '.partial')
    parent = _directory(destination.parent, trusted_uid)
    try:
        if os.path.lexists(destination) or os.path.lexists(partial):
            raise FileExistsError('refusing existing replay destination or partial')
        # Authenticate the input before creating a derived destination.
        payloads = _snapshot(capture, expected_manifest_sha256, trusted_uid)
        os.mkdir(partial.name, 0o700, dir_fd=parent)
        os.fsync(parent)
        try:
            profile = decode_capture_profile(payloads['profile.json'])
            channels = capture_channels(profile)
            binding = _json(payloads, 'binding.json')
            terminal = _json(payloads, 'terminal.json')
            storage = _json(payloads, 'storage-report.json')
            recovered_shutdown = recover_delivery_shutdown and delivery_shutdown_only(terminal, storage, set(channels))
            if (profile['schema_version'] != CONTINUOUS_PROFILE
                    or binding.get('schema_version') != CONTINUOUS_SCHEMA
                    or terminal.get('schema_version') != CONTINUOUS_SCHEMA
                    or terminal.get('setup_ready') is not True
                    or terminal.get('measurement_complete') is not False
                    or storage.get('schema_version') != 'ambit.observer-capture-storage/v0.1'
                    or storage.get('measurement_complete') is not False
                    or terminal.get('storage') != storage
                    or (not recovered_shutdown and (terminal.get('raw_sources_finalized') is not True
                        or storage.get('errors') != []))
                    or set(storage.get('streams', {})) != set(channels)
                    or not set(storage.get('archive_terminal_receipts', {})) <= set(channels)
                    or set(binding.get('collector_pids', {})) != set(channels)
                    or binding.get('capture_scope') != 'target_and_descendants'
                    or binding.get('capture_cgroup') != profile['capture_cgroup']
                    or type(binding.get('target_cgroup_id')) is not int
                    or any(type(pid) is not int or pid <= 1 for pid in binding['collector_pids'].values())
                    or len(set(binding['collector_pids'].values())) != len(channels)
                    or any(terminal.get(key) != binding.get(key) for key in ('session_id', 'source_host', 'boot_id'))):
                raise ValueError('capture/storage report disagrees or sources are unfinished')
            recording_policy = profile.get('recording_policy')
            if recording_policy is not None:
                if storage['streams']['filesystem'].get('prefetch_capacity_bytes') != recording_policy['filesystem_prefetch_bytes']:
                    raise ValueError('filesystem recording policy and retained prefetch disagree')
                if (binding.get('host_identity_kind') == 'linux-native'
                        and (binding.get('observer_cpu_affinity') != recording_policy['cpu_affinity']
                             or binding.get('observer_cpu_affinity_source') != 'live-linux')):
                    raise ValueError('operator CPU recording policy binding disagrees')
            from .observer_capture_storage import verify_filesystem_output_evidence
            verify_filesystem_output_evidence(profile, terminal, payloads)
            sources = {}
            for channel in channels:
                config, metadata = _source_config(payloads, channel, profile, binding)
                if channel not in ('process', 'success'):
                    terminal_name = 'collector-terminal.json' if channel == 'filesystem' else 'terminal.json'
                    if channel + '/' + terminal_name not in payloads:
                        raise ValueError('native terminal metadata is unavailable')
                report = _json(payloads, channel + '/recording-report.json')
                source = _json(payloads, channel + '/recording-source.json')
                receipt = storage['archive_terminal_receipts'].get(channel)
                context = report['source_context']
                if (report.get('schema_version') not in ('ambit.observer-recording-report/v0.1', 'ambit.observer-recording-report/v0.2')
                        or report != storage['streams'][channel] or context != source.get('source_context')
                        or report.get('status') != 'eof' or report.get('measurement_complete') is not False
                        or report.get('native_channel_clean') is not None or report.get('pending_bytes') != 0
                        or report.get('stream_id') != _hash(_canonical(context))
                        or any(type(report.get(key)) is not int or report[key] < 0
                            for key in ('records_written', 'bytes_read'))):
                    raise ValueError('archive source/receipt binding disagrees')
                mount_policy = config.get('checkpoint_mount')
                mount_source = channel + '/' + CHECKPOINT_MOUNTS
                mount_report = None
                mount_match_count = 0
                if mount_policy is not None:
                    mount_report = _json(payloads, mount_source)
                    verify_report(mount_report, mount_policy, context, report['stream_id'])
                    mount_path = mount_policy['path'].encode('ascii')
                elif mount_source in payloads:
                    raise ValueError('unexpected checkpoint mount report')
                if report['schema_version'].endswith('/v0.2'):
                    terminal_pin = report.get('storage_terminal_sha256')
                else:
                    terminal_pin = receipt.get('terminal_sha256') if isinstance(receipt, dict) else None
                if not valid_digest(terminal_pin):
                    raise ValueError('source has no immutable closure pin for archive replay')
                if receipt is not None and (not isinstance(receipt, dict)
                        or receipt.get('schema_version') != 'ambit.observer-archive-terminal-receipt/v0.1'
                        or receipt.get('stream_id') != report['stream_id']
                        or receipt.get('archive_root') != profile['storage']['archive']
                        or receipt.get('terminal_sha256') != terminal_pin
                        or receipt.get('measurement_complete') is not False):
                    raise ValueError('archive source/receipt binding disagrees')
                directory = partial / channel
                directory.mkdir(mode=0o700)
                name = ('events.jsonl' if channel in ('process', 'success') else
                    'filesystem.raw' if channel == 'filesystem' else 'events.raw')
                output = directory / name
                count = size = 0
                checked_context = False

                def check_context(initial: bytes) -> None:
                    expected, bundle, encoding, record_size = source_bundle(config, metadata, initial,
                        trusted_uid=source_uid, storage_generation_id=context['storage_generation_id'])
                    if (expected != context or _hash(bundle) != context['source_context_sha256']
                            or source.get('encoding') != encoding or source.get('record_bytes') != record_size):
                        raise ValueError('archived native context/source binding disagrees')

                if channel not in ('process', 'success'):
                    check_context(b'')
                    checked_context = True
                with output.open('xb') as stream:
                    for record in iter_archive_records(archive, report['stream_id'],
                            expected_terminal_sha256=terminal_pin):
                        if not checked_context:
                            check_context(record)
                            checked_context = True
                        if mount_report is not None and select_failed_open(record, mount_path) is not None:
                            if mount_match_count < len(mount_report['observations']):
                                observation = mount_report['observations'][mount_match_count]
                                if (not isinstance(observation, dict) or type(observation.get('ordinal')) is not int
                                        or observation['ordinal'] != count):
                                    raise ValueError('checkpoint observation record ordinal disagrees')
                                verify_observation_source(observation, record, mount_policy)
                            mount_match_count += 1
                        stream.write(record)
                        count += 1
                        size += len(record)
                    stream.flush()
                    os.fchmod(stream.fileno(), 0o400)
                    os.fsync(stream.fileno())
                if not checked_context or count != report['records_written'] or size != report['bytes_read']:
                    raise ValueError('archive restored transport counts disagree')
                if mount_report is not None:
                    if mount_match_count != mount_report['matched']:
                        raise ValueError('checkpoint mount report count disagrees with archive')
                    write_new(directory / CHECKPOINT_MOUNTS, payloads[mount_source])
                from .nfs_open_identity import DOMAIN, POLICY, SIDECAR
                if channel == 'filesystem' and POLICY in profile:
                    for sidecar in (DOMAIN, SIDECAR):
                        write_new(partial / sidecar, payloads[sidecar])
                for basename in ('context.jsonl', 'runtime-provenance.json', 'collector-terminal.json',
                        'terminal.json', 'collector.stderr', 'collector.stdout', 'collector-output-health.json'):
                    key = channel + '/' + basename
                    if key in payloads:
                        write_new(directory / basename, payloads[key])
                leaf = _directory(directory, trusted_uid)
                try:
                    os.fsync(leaf)
                finally:
                    os.close(leaf)
                sources[channel] = dict(stream_id=report['stream_id'], record_count=count, native_bytes=size,
                    raw_path=channel + '/' + name, source_context_sha256=context['source_context_sha256'],
                    archive_terminal_sha256=terminal_pin)
            for original, restored in (('profile.json', 'capture-profile.json'), ('binding.json', 'capture-binding.json'),
                    ('terminal.json', 'capture-terminal.json'), ('storage-report.json', 'capture-storage-report.json')):
                write_new(partial / restored, payloads[original])
            result = dict(schema_version='ambit.observer-capture-replay/v0.1',
                source_capture_manifest_sha256=expected_manifest_sha256, sources=sources, source_uid=source_uid,
                original_capture_lifecycle_complete=terminal['capture_lifecycle_complete'],
                native_semantics_verified=False, verification='transport-byte-replay-pass',
                measurement_complete=False, scientific_measurement=False)
            if recovered_shutdown:
                result['delivery_shutdown_recovered'] = True
            write_new(partial / 'replay.json', _canonical(result))
            manifest = ''.join(_hash(read_bytes(path, trusted_uid)) + '  ' + path.relative_to(partial).as_posix() + '\n'
                for path in sorted(partial.rglob('*')) if path.is_file() and path.suffix != '.raw'
                    and path.name != 'events.jsonl')
            # Raw streams can exceed memory/parser metadata bounds: hash in chunks.
            for source in sources.values():
                digest = hashlib.sha256()
                with (partial / source['raw_path']).open('rb') as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        digest.update(block)
                manifest += digest.hexdigest() + '  ' + source['raw_path'] + '\n'
            write_new(partial / 'SHA256SUMS', manifest.encode())
            descriptor = _directory(partial, trusted_uid)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            _rename_noreplace(parent, partial.name, destination.name)
            os.fsync(parent)
            return result
        except Exception as error:
            if partial.exists():
                write_new(partial / 'replay-failure.json', _canonical(dict(error_type=type(error).__name__,
                    detail=str(error)[:512], measurement_complete=False)))
            raise
    finally:
        os.close(parent)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-observer-capture-replay')
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--capture-manifest-sha256', required=True)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--trusted-uid', type=int, default=0)
    parser.add_argument('--source-uid', type=int, default=0)
    parser.add_argument('--recover-delivery-shutdown', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = materialize_capture(args.capture, FilesystemArchive(args.archive, trusted_uid=args.trusted_uid, create=False),
            args.output, expected_manifest_sha256=args.capture_manifest_sha256,
            trusted_uid=args.trusted_uid, source_uid=args.source_uid,
            recover_delivery_shutdown=args.recover_delivery_shutdown)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as error:
        print(f'ambit-observer-capture-replay: {type(error).__name__}: {error}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
