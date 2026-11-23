"""Recover the three individually sealed cavity attribution streams and SPANK notices."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tarfile


CHANNELS = {'filesystem': 'filesystem.raw', 'process': 'events.jsonl', 'success': 'events.jsonl'}


def locally_sealed_records(spool: Path, archive, report: dict):
    """Read a pinned local terminal, including segments already reclaimed to the archive."""
    from src.ambit.observer_segment_storage import _descriptor, _read, _records, _terminal

    directory = spool / 'streams' / report['stream_id']
    payload = _read(directory / 'terminal.json', 0)
    terminal = _terminal(json.loads(payload))
    if (sha256(payload).hexdigest() != report['storage_terminal_sha256']
            or terminal['source_context'] != report['source_context'] or terminal['stream_id'] != report['stream_id']):
        raise ValueError('sealed local stream identity disagrees')
    first = 0
    for ordinal, reference in enumerate(terminal['segments']):
        prefix = directory / f'{ordinal:020d}'
        raw = _read(prefix.with_suffix('.segment.json'), 0)
        descriptor = _descriptor(json.loads(raw))
        if (reference['ordinal'] != ordinal or sha256(raw).hexdigest() != reference['descriptor_sha256']
                or descriptor['stream_id'] != terminal['stream_id'] or descriptor['ordinal'] != ordinal
                or descriptor['first_record'] != first or descriptor['source_context'] != terminal['source_context']):
            raise ValueError('sealed local segment identity or order disagrees')
        local = prefix.with_suffix('.data')
        if not os.path.lexists(local):
            archive.verify(descriptor)
            local = archive.location(descriptor) / 'payload'
        yield from _records(local, descriptor, 0)
        first += descriptor['record_count']
    if first != terminal['record_count']:
        raise ValueError('sealed local stream record total disagrees')


def main() -> None:
    audit = json.load(sys.stdin)
    host, session_id, release_id, runtime_pin = sys.argv[1:]
    if (os.uname().nodename != host or audit['host'] != host or audit['session_id'] != session_id
            or not re.fullmatch(r'obs-live-worker-profiles-cavity-(screen-002|restart-check)', session_id)
            or re.fullmatch('[0-9a-f]{64}', release_id) is None or audit['release_id'] != release_id):
        raise ValueError('cavity selected evidence scope disagrees')
    release = Path('/opt/ambit/slurm-observer') / release_id
    runtime = release / 'runtime.pyz'
    if sha256(runtime.read_bytes()).hexdigest() != runtime_pin:
        raise ValueError('retained runtime pin disagrees')
    sys.path.insert(0, str(runtime))
    from src.ambit.observer_capture_replay import _snapshot, _source_config
    from src.ambit.observer_recording_worker import source_bundle
    from src.ambit.observer_segment_storage import FilesystemArchive, iter_archive_records
    from src.ambit.slurm_observer_release import verify_release

    root = Path('/var/lib/ambit/observer-sessions') / session_id
    capture_pin = audit['manifests']['capture']['sha256']
    notices_pin = audit['manifests']['notices']['sha256']
    metadata = _snapshot(root / 'capture', capture_pin, 0)
    notices = _snapshot(root / 'notices', notices_pin, 0)
    binding = json.loads(metadata['binding.json'])
    terminal = json.loads(metadata['terminal.json'])
    storage = json.loads(metadata['storage-report.json'])
    profile = json.loads(metadata['profile.json'])
    if (binding != audit['binding'] or terminal != audit['capture_terminal']
            or terminal['storage'] != storage or profile != verify_release(release)['capture_profile']):
        raise ValueError('retained capture metadata or release disagrees')
    archive = FilesystemArchive(Path(profile['storage']['archive']), create=False)
    files = {'capture-binding.json': metadata['binding.json'], 'capture-terminal.json': metadata['terminal.json'],
             'capture-storage-report.json': metadata['storage-report.json'],
             'filesystem/collector-terminal.json': metadata['filesystem/collector-terminal.json']}
    statuses = {name: {'status': 'outside-selected-source-replay'}
                for name in storage['streams'] if name not in CHANNELS}
    for channel, filename in CHANNELS.items():
        config, source_metadata = _source_config(metadata, channel, profile, binding)
        report = storage['streams'][channel]
        closure = storage['archive_terminal_receipts'].get(channel)
        context = report['source_context']
        source = json.loads(metadata[f'{channel}/recording-source.json'])
        if (json.loads(metadata[f'{channel}/recording-report.json']) != report or source['source_context'] != context
                or report['status'] != 'eof' or report['pending_bytes'] != 0):
            raise ValueError(f'selected stream is not independently closed: {channel}')
        terminal_pin = report['storage_terminal_sha256']
        if closure is None:
            records = locally_sealed_records(Path(profile['storage']['spool']), archive, report)
            status = 'verified-sealed-spool-bytes'
        else:
            if (closure['stream_id'], closure['archive_root'], closure['terminal_sha256']) != (
                    report['stream_id'], str(archive.root), terminal_pin):
                raise ValueError(f'selected archive closure disagrees: {channel}')
            records = iter_archive_records(archive, report['stream_id'], expected_terminal_sha256=terminal_pin)
            status = 'verified-archived-bytes'
        buffer = BytesIO()
        count = 0
        for data in records:
            if count == 0:
                initial = b'' if channel == 'filesystem' else data
                expected, bundle, encoding, width = source_bundle(config, source_metadata, initial,
                    trusted_uid=0, storage_generation_id=context['storage_generation_id'])
                if (expected != context or sha256(bundle).hexdigest() != context['source_context_sha256']
                        or source['encoding'] != encoding or source['record_bytes'] != width):
                    raise ValueError(f'selected stream context disagrees: {channel}')
            buffer.write(data)
            count += 1
        if count == 0 or count != report['records_written'] or buffer.tell() != report['bytes_read']:
            raise ValueError(f'selected replay counts disagree: {channel}')
        files[f'{channel}/{filename}'] = buffer.getvalue()
        statuses[channel] = {'status': status, 'records': count, 'terminal_sha256': terminal_pin,
                             'collector_exit_code': terminal['collector_exit_codes'][channel]}

    scope = 'filesystem-process-exec-and-slurm-notices'
    result = dict(coverage=scope, capture_manifest_sha256=capture_pin, sources=statuses)
    files['selected-replay.json'] = json.dumps(result, sort_keys=True).encode()
    manifest = ''.join(sha256(data).hexdigest() + '  ' + name + '\n' for name, data in sorted(files.items())).encode()
    files['SHA256SUMS'] = manifest
    notices['SHA256SUMS'] = (root / 'notices/SHA256SUMS').read_bytes()
    if sha256(notices['SHA256SUMS']).hexdigest() != notices_pin:
        raise ValueError('original notices manifest changed')
    label = session_id.removeprefix('obs-live-')
    path = Path('/var/lib/ambit/qualification-evidence') / f'{session_id}-selected-cavity-v02.tar.gz'
    os.umask(0o077)
    with path.open('xb') as destination, tarfile.open(fileobj=destination, mode='w:gz', compresslevel=1) as tar:
        for prefix, payload in ((f'obs-replay-{label}', files), (f'{session_id}/notices', notices)):
            for name, data in payload.items():
                member = tarfile.TarInfo(f'{prefix}/{name}')
                member.mode, member.size = 0o400, len(data)
                tar.addfile(member, BytesIO(data))
    path.chmod(0o400)
    print(json.dumps(dict(archive=dict(host=host, path=str(path), bytes=path.stat().st_size,
        sha256=sha256(path.read_bytes()).hexdigest(), replay_manifest_sha256=sha256(manifest).hexdigest(),
        notices_manifest_sha256=notices_pin), replay=dict(coverage=scope, native_source_audit=dict(sources=statuses)))))


if __name__ == '__main__':
    main()
