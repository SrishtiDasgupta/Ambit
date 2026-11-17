"""Small isolated backend exercise using actual delivery worker processes.

Synthetic numbered/repeated bytes test storage, not native sensor visibility.
Only freshly created probe namespaces and owned child processes are touched.
This is not a steady-state benchmark or a power-loss durability claim.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import uuid

from .observer_capture_storage import module_command, _spawn, _stop_owned
from .observer_segment_storage import (
    SegmentStore, SegmentWriter, FilesystemArchive, iter_archive_records, _private,
)
from .observer_storage_io import read_bytes, write_new
from .observer_delivery_worker import READY
from .process_channel_runtime_linux import _read_ready
from .slurm_observer_capture import _CHANNELS
from .slurm_observer_service import _canonical, _directory


def run_storage_probe(local_parent: Path, archive_parent: Path, probe_id: str, *,
                      trusted_uid: int = 0, record_bytes: int = 4096,
                      records_per_source: int = 64, timeout_seconds: int = 120) -> dict:
    """Verify a finite synthetic batch with two workers and an owned worker kill.

    Parents must already exist with protected ancestry. A failed probe preserves
    its files for diagnosis. Nothing existing is cleaned, overwritten or chmodded.
    Each host has its own archive namespace; cross-client lock contention is a
    separate gate, not established by this probe.
    """
    if (type(trusted_uid) is not int or trusted_uid != os.geteuid()
            or not isinstance(probe_id, str) or not re.fullmatch(r'obs-store-[a-z0-9-]{1,48}', probe_id)
            or type(record_bytes) is not int or not 128 <= record_bytes <= 65536
            or type(records_per_source) is not int or not 32 <= records_per_source <= 128
            or type(timeout_seconds) is not int or not 5 <= timeout_seconds <= 600):
        raise ValueError('invalid storage probe inputs')
    for path in (local_parent, archive_parent):
        fd = _directory(path, trusted_uid)
        os.close(fd)
    if (local_parent == archive_parent or local_parent in archive_parent.parents
            or archive_parent in local_parent.parents):
        raise ValueError('probe local and archive trees must be separate')
    host = socket.gethostname()
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', host):
        raise ValueError('unsupported actual host name')
    root = local_parent / probe_id
    namespace = archive_parent / probe_id
    remote = namespace / host
    if os.path.lexists(root) or os.path.lexists(remote):
        raise FileExistsError('refusing existing probe namespace')
    # Probe root creation is itself an access/custody test on the actual backend.
    _private(namespace, trusted_uid)
    remote.mkdir(mode=0o700)
    root.mkdir(mode=0o700)
    writers = {}
    workers = []
    owned = []
    stops = []
    started = time.monotonic()
    deadline = started + timeout_seconds

    def record(index: int) -> bytes:
        # Equal payloads across sources and repeated occurrences are deliberate.
        return (index % 4).to_bytes(4, 'big') + b'x' * (record_bytes - 4)

    def wait_for(predicate, phase: str) -> None:
        while not predicate():
            if time.monotonic() >= deadline:
                raise TimeoutError('storage probe timed out: ' + phase)
            if any(handle.poll() is not None for handle in workers):
                raise ValueError('delivery worker exited before ' + phase)
            time.sleep(0.02)

    try:
        store = SegmentStore(root / 'spool', trusted_uid=trusted_uid)
        archive = FilesystemArchive(remote, trusted_uid=trusted_uid)
        payload = _canonical(dict(schema_version='ambit.observer-delivery-configuration/v0.1',
            spool=str(store.root), archive=str(archive.root), lease_seconds=1, poll_seconds=0.01))
        config = root / 'delivery.json'
        write_new(config, payload)
        command = module_command('src.ambit.observer_delivery_worker') + [
            '--configuration', str(config), '--configuration-sha256', hashlib.sha256(payload).hexdigest(),
            '--trusted-uid', str(trusted_uid)]
        launched = 0

        def launch():
            nonlocal launched
            launched += 1
            read_fd,write_fd=os.pipe()
            try:
                handle = _spawn(command + ['--report', str(root / f'worker-{launched}-report.json'),
                    '--ready-fd',str(write_fd)],root,f'worker-{launched}',pass_fds=(write_fd,))
                owned.append(handle)
            except BaseException:
                os.close(read_fd)
                raise
            finally:
                os.close(write_fd)
            if _read_ready(read_fd,min(10,timeout_seconds))!=READY or handle.poll() is not None:
                raise ValueError('delivery worker did not establish readiness')
            return handle

        context_bytes = b'synthetic-storage-probe-not-native-observations'
        for channel in _CHANNELS:
            context = dict(source_host=host, boot_id=str(uuid.uuid4()),
                producer_instance_id='storage-probe:' + str(uuid.uuid4()), channel=channel,
                capture_session_id=probe_id, source_context_sha256=hashlib.sha256(context_bytes).hexdigest(),
                storage_generation_id=str(uuid.uuid4()))
            writers[channel] = SegmentWriter(store, context, context_payload=context_bytes,
                segment_bytes=record_bytes * 8, interval_seconds=1)
        workers.extend((launch(), launch()))
        half = records_per_source // 2
        for index in range(half):
            for writer in writers.values():
                writer.append(record(index))
        wait_for(lambda: sum(store.status()['states'].get(state, 0)
            for state in ('acknowledged', 'reclaimed')) > 0, 'first actual acknowledgement')
        interrupted = workers.pop(0)
        interrupted.kill()
        interrupted_code = interrupted.wait(timeout=5)
        if interrupted_code != -9:
            raise ValueError('owned worker interruption was not observed')
        workers.append(launch())
        for index in range(half, records_per_source):
            for writer in writers.values():
                writer.append(record(index))
        for writer in writers.values():
            writer.close()
        wait_for(lambda: all((writer.directory / 'archive-terminal-receipt.json').is_file()
            and all(item['state'] == 'reclaimed' for item in store.segments(writer.stream_id))
            for writer in writers.values()), 'archive closure and local reclamation')
        streams = {}
        # The replay uses archive files only, with local raw segments already gone.
        for channel, writer in writers.items():
            receipt = json.loads(read_bytes(writer.directory / 'archive-terminal-receipt.json', trusted_uid))
            count = 0
            for actual in iter_archive_records(archive, writer.stream_id,
                    expected_terminal_sha256=receipt['terminal_sha256']):
                if actual != record(count):
                    raise ValueError('archive occurrence bytes or order disagree')
                count += 1
            if count != records_per_source:
                raise ValueError('archive occurrence count disagrees')
            remaining = len(list(writer.directory.glob('*.data')))
            if remaining:
                raise ValueError('acknowledged local raw segments remain')
            streams[channel] = dict(stream_id=writer.stream_id, replayed_records=count,
                terminal_sha256=receipt['terminal_sha256'], local_segments_remaining=remaining)
        stops = [_stop_owned(handle, 2) for handle in workers]
        if any(item['returncode'] != 0 or item.get('reap_timeout') for item in stops):
            raise ValueError('owned delivery workers did not close cleanly')
        reports = {f'worker-{index}': json.loads(read_bytes(root / f'worker-{index}-report.json', trusted_uid))
            for index in range(1, launched + 1) if (root / f'worker-{index}-report.json').is_file()}
        elapsed = time.monotonic() - started
        result = dict(schema_version='ambit.observer-storage-probe/v0.1', probe_id=probe_id,
            source_host=host, scope='synthetic-six-source-storage-and-worker-restart',
            archive=str(remote), spool=str(store.root), streams=streams,
            interrupted_worker_returncode=interrupted_code, replacement_worker_started=True,
            worker_stops=stops, worker_reports=reports, pending_bytes=store.status()['unacknowledged_bytes'],
            record_bytes=record_bytes, synthetic_bytes=record_bytes * records_per_source * len(writers),
            elapsed_seconds=elapsed, rate_basis='finite-batch-not-sustained-throughput',
            verification='scoped-storage-probe-pass', measurement_complete=False,
            scientific_measurement=False, native_sources_qualified=False,
            cross_client_locking_qualified=False, workflow_independence_qualified=False,
            backend_power_loss_durability_qualified=False)
        write_new(root / 'qualification.json', _canonical(result))
        return result
    except Exception as error:
        write_new(root / 'failure.json', _canonical(dict(error_type=type(error).__name__,
            detail=str(error)[:512], worker_stops=stops, measurement_complete=False)))
        raise
    finally:
        for writer in writers.values():
            writer.abort()
        for handle in owned:
            _stop_owned(handle, 2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog='ambit-observer-storage-probe')
    parser.add_argument('--local-parent', type=Path, required=True)
    parser.add_argument('--archive-parent', type=Path, required=True)
    parser.add_argument('--probe-id', required=True)
    parser.add_argument('--trusted-uid', type=int, default=0)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(run_storage_probe(args.local_parent, args.archive_parent, args.probe_id,
            trusted_uid=args.trusted_uid), sort_keys=True))
        return 0
    except Exception as error:
        print(f'ambit-observer-storage-probe: {type(error).__name__}: {error}', file=sys.stderr)
        return 65


if __name__ == '__main__':
    raise SystemExit(main())
