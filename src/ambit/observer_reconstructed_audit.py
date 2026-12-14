"""Audit sealed reconstructed files without altering source capture or archive.

Byte integrity, native source health and workflow attribution are separate claims.
The expected manifest pins come from the trusted reconstruction procedure, not
from workflow-provided paths or stdout. Native validators remain in-memory;
sources are read lazily to avoid retaining all six input files together.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterator, Mapping
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

from .observer_capture_replay import _manifest_members, delivery_shutdown_only
from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01
from .network_dns_dynamic_capture import DNS_DYNAMIC_RECORD_BYTES
from .network_socket_record_decoder import socket_record_bytes
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .observer_source_health import audit_native_sources
from .observer_storage_io import open_regular, valid_digest, write_new
from .slurm_observer_capture import capture_channels, decode_capture_profile
from .slurm_observer_service import _canonical, _directory, _identity


class _VerifiedPayloads(Mapping[str, bytes]):
    """Verify every member first, then recheck bytes whenever a decoder reads it."""

    def __init__(self, root: Path, pins: dict[str, str], uid: int):
        self.root, self.pins, self.uid = root, pins, uid

    def _read(self, name: str, *, materialize: bool) -> tuple[bytes, int, int]:
        pin = self.pins[name]
        fd = open_regular(self.root / name, self.uid)
        try:
            before = os.fstat(fd)
            if stat.S_IMODE(before.st_mode) != 0o400:
                raise ValueError('reconstructed member is not sealed')
            digest = hashlib.sha256()
            chunks = []
            lines = 0
            with os.fdopen(os.dup(fd), 'rb') as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(block)
                    lines += block.count(b'\n')
                    if materialize:
                        chunks.append(block)
            if (_identity(before) != _identity(os.fstat(fd))
                    or digest.hexdigest() != pin):
                raise ValueError('reconstructed member bytes disagree: ' + name)
            return b''.join(chunks), before.st_size, lines
        finally:
            os.close(fd)

    def __getitem__(self, name: str) -> bytes:
        return self._read(name, materialize=True)[0]

    def __iter__(self) -> Iterator[str]:
        return iter(self.pins)

    def __len__(self) -> int:
        return len(self.pins)


def audit_reconstructed_capture(replay: Path, output: Path, *, replay_manifest_sha256: str,
                                capture_manifest_sha256: str, trusted_uid: int = 0) -> dict:
    """Verify custody and input pins, replay native semantics, publish a fresh report.

    A valid audit report can describe incomplete or invalid sensor records. Such a
    report is not a successful measurement. Custody/binding failures publish none.
    No archive, service, collector or workload is changed by this operation.
    """
    if (type(trusted_uid) is not int or trusted_uid != os.geteuid()
            or not valid_digest(capture_manifest_sha256)
            or not replay.is_absolute() or '..' in replay.parts
            or not output.is_absolute() or '..' in output.parts):
        raise ValueError('invalid audit owner, path or capture pin')
    if replay == output or replay in output.parents:
        raise ValueError('audit output must be outside the input tree')
    parent = _directory(output.parent, trusted_uid)
    try:
        if os.path.lexists(output):
            raise FileExistsError('refusing existing audit output')
        pins = _manifest_members(replay, replay_manifest_sha256, trusted_uid)
        payloads = _VerifiedPayloads(replay, pins, trusted_uid)
        facts = {name: payloads._read(name, materialize=False)[1:] for name in pins}
        restored = json.loads(payloads['replay.json'])
        profile = decode_capture_profile(payloads['capture-profile.json'])
        channels = capture_channels(profile)
        if (restored.get('schema_version') != 'ambit.observer-capture-replay/v0.1'
                or restored.get('source_capture_manifest_sha256') != capture_manifest_sha256
                or type(restored.get('source_uid')) is not int or restored['source_uid'] != 0
                or restored.get('native_semantics_verified') is not False
                or restored.get('measurement_complete') is not False
                or restored.get('scientific_measurement') is not False
                or restored.get('verification') != 'transport-byte-replay-pass'
                or type(restored.get('original_capture_lifecycle_complete')) is not bool
                or set(restored.get('sources', {})) != set(channels)):
            raise ValueError('reconstruction source binding disagrees')
        allowed = {'replay.json', 'capture-profile.json', 'capture-binding.json',
                   'capture-terminal.json', 'capture-storage-report.json',
                   'filesystem/collector.stdout'}
        from .nfs_open_identity import DOMAIN, POLICY, SIDECAR
        if POLICY in profile:
            allowed.update((DOMAIN,SIDECAR))
        recording = profile.get('recording_policy')
        async_output = recording is not None and recording.get('filesystem_output_mode') == 'native-async-v0.1'
        if async_output:
            allowed.add('filesystem/collector-output-health.json')
        mount_summary = None
        if recording is not None and 'checkpoint_mount' in recording:
            from .checkpoint_mount_observation import ARTIFACT, verify_report
            mount_name = 'filesystem/' + ARTIFACT
            allowed.add(mount_name)
            mounts = json.loads(payloads[mount_name])
            filesystem = restored['sources']['filesystem']
            storage = json.loads(payloads['capture-storage-report.json'])
            verify_report(mounts, recording['checkpoint_mount'],
                storage['streams']['filesystem']['source_context'], filesystem['stream_id'])
            sampled = sum(observation['status'] == 'sampled' for observation in mounts['observations'])
            mount_summary = dict(matched=mounts['matched'], omitted=mounts['omitted'],
                sampled=sampled, unavailable=len(mounts['observations']) - sampled)
        for channel in channels:
            raw = channel + '/' + ('events.jsonl' if channel in ('process', 'success') else
                'filesystem.raw' if channel == 'filesystem' else 'events.raw')
            source = restored['sources'][channel]
            if (source.get('raw_path') != raw or type(source.get('native_bytes')) is not int
                    or raw not in facts or source['native_bytes'] != facts[raw][0]
                    or type(source.get('record_count')) is not int or source['record_count'] < 0
                    or any(not valid_digest(source.get(key)) for key in
                           ('stream_id', 'source_context_sha256', 'archive_terminal_sha256'))):
                raise ValueError('reconstruction source size or identity disagrees')
            if channel in ('process', 'success'):
                expected_count = facts[raw][1]
            else:
                if channel in ('network-connect', 'network-transfer'):
                    width = socket_record_bytes(decode_network_sensor_record(payloads[channel + '/context.jsonl']))
                else:
                    width = {'filesystem': FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                             'network-dns': DNS_DYNAMIC_RECORD_BYTES}[channel]
                if facts[raw][0] % width:
                    raise ValueError('reconstruction ends in a partial transport record')
                expected_count = facts[raw][0] // width
            if source['record_count'] != expected_count:
                raise ValueError('reconstruction transport record count disagrees')
            allowed.add(raw)
            allowed.update(channel + '/' + leaf for leaf in ('context.jsonl', 'runtime-provenance.json',
                'collector-terminal.json', 'terminal.json', 'collector.stderr'))
        if not set(pins) <= allowed:
            raise ValueError('unexpected reconstructed input member')
        binding = json.loads(payloads['capture-binding.json'])
        terminal = json.loads(payloads['capture-terminal.json'])
        recovered_shutdown = restored.get('delivery_shutdown_recovered', False)
        if (type(recovered_shutdown) is not bool
                or (recovered_shutdown and (restored['original_capture_lifecycle_complete']
                    or not delivery_shutdown_only(
                        terminal, json.loads(payloads['capture-storage-report.json']), set(channels))))):
            raise ValueError('reconstruction shutdown status disagrees with sealed capture')
        result = audit_native_sources(profile, binding, terminal, payloads)
        if POLICY in profile:
            from .nfs_open_identity import handle_index
            from .study_history_noaa import file_records
            index = handle_index(payloads, binding['source_host'], file_records(payloads))
            result['nfs_verified_successful_opens'] = len(index)
        if mount_summary is not None:
            result['checkpoint_mount_observations'] = mount_summary
        result.update(replay_manifest_sha256=replay_manifest_sha256,
            capture_manifest_sha256=capture_manifest_sha256,
            original_capture_lifecycle_complete=restored['original_capture_lifecycle_complete'],
            scientific_measurement=False)
        if recovered_shutdown:
            result['delivery_shutdown_recovered'] = True
        elif not restored['original_capture_lifecycle_complete']:
            result['all_sources_clean'] = False
        # Detect inventory/manifest changes before publishing the derived result.
        if _manifest_members(replay, replay_manifest_sha256, trusted_uid) != pins:
            raise ValueError('reconstructed inventory changed during audit')
        for name in pins:
            payloads._read(name, materialize=False)
        write_new(output, _canonical(result))
        return result
    finally:
        os.close(parent)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-observer-source-audit')
    parser.add_argument('--replay', type=Path, required=True)
    parser.add_argument('--replay-manifest-sha256', required=True)
    parser.add_argument('--capture-manifest-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--trusted-uid', type=int, default=0)
    args = parser.parse_args(argv)
    try:
        result = audit_reconstructed_capture(args.replay, args.output,
            replay_manifest_sha256=args.replay_manifest_sha256,
            capture_manifest_sha256=args.capture_manifest_sha256, trusted_uid=args.trusted_uid)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as error:
        print(f'ambit-observer-source-audit: {type(error).__name__}: {error}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
