"""Replay fixed NOAA profile evidence and distinguish the two network legs."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .network_dns_dynamic_capture import decode_dynamic_dns_records
from .network_socket_record_decoder import socket_record_bytes
from .schemas.network_sensor_records import NetworkOperation, NetworkTransport
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .worker_profile_replay import (
    HOSTS, _fixed_records, _native_notices, _network_probe, _open_receipt, _rank_process_intervals,
    _socket_records_for_pids, _verified_members,
)


def _proxy_operations(pid, cgroup, namespace, begin, end, connects, transfers, *, strict=False):
    def match(row):
        return (row.tgid == pid and row.cgroup_id == cgroup and row.network_namespace_inode == namespace
                and row.transport is NetworkTransport.TCP and begin <= row.entry_boot_ns <= row.exit_boot_ns <= end)

    def proxy_peer(row):
        peer = row.remote_endpoint
        return peer is not None and peer.address == b'127.0.0.1' and peer.port in (18380, 18381, 18382)

    eligible = [(ordinal, conn) for ordinal, conn in connects if match(conn) and proxy_peer(conn)
                and conn.operation is NetworkOperation.CONNECT and conn.result_errno in (0, 115)]
    operations = []
    for index, (ordinal, conn) in enumerate(eligible):
        successor = min((later.entry_boot_ns for other, (_, later) in enumerate(eligible)
                         if strict and other != index and later.socket_cookie == conn.socket_cookie
                         and later.entry_boot_ns >= conn.exit_boot_ns), default=end)
        records = [dict(record=n, direction=row.operation.value, bytes=row.bytes_transferred,
                        peer_port=row.remote_endpoint.port)
                   for n, row in transfers if match(row) and proxy_peer(row)
                   and row.socket_cookie == conn.socket_cookie and row.result_errno == 0
                   and conn.exit_boot_ns <= row.entry_boot_ns and (row.bytes_transferred or 0) > 0
                   and row.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE)
                   # The named proxy is redirected from listener 18380 to 18381 or 18382.
                   and (not strict or row.exit_boot_ns <= successor)]
        operations.append(dict(connection_record=ordinal, socket_cookie=conn.socket_cookie,
                               peer_port=conn.remote_endpoint.port, transfer_records=records))
    return operations


def _source_windows(data, pids):
    def socket_rows(source):
        context = decode_network_sensor_record(data[f'{source}/context.jsonl'])
        return tuple(_socket_records_for_pids(data[f'{source}/events.raw'], socket_record_bytes(context), pids))
    return socket_rows('network-connect'), socket_rows('network-transfer')


def _opens(files, pin, pid, cgroup, begin, end, targets):
    return [_open_receipt(n, row, pin) for n, row in files if row.tgid == pid and row.cgroup_id == cgroup
            and begin <= row.entry_boot_ns <= row.exit_boot_ns <= end and row.result >= 0
            and row.object_enriched and row.input_path in targets]


def _file_name(day):
    return 'oisst-avhrr-v02r01.' + day.replace('-', '') + '.nc'


def _site_rows(site, case, workers):
    job_id, mode = case['job_id'], case['launch']['mode']
    attachment = [(n, row) for n, row in site['attachments'] if f' {job_id}.0 {mode} ' in row]
    windows = [w[edge]['observed_boottime_ns'] for w in workers for edge in ('begin', 'end')]
    offset = site['wall_ns'] - site['boot_ns']
    begin, end = min(windows) + offset, max(windows) + offset
    port = '18381' if mode == 'noaa-allow' else '18382'
    # The proxy timestamps the completed CONNECT exchange. Keep source rows
    # scoped to the observed job interval and policy listener on this host.
    proxy = []
    for n, row in site['proxy']:
        fields = row.split()
        seconds, milliseconds = fields[0].split('.')
        time_ns = (int(seconds) * 1000 + int(milliseconds)) * 1_000_000
        if fields[1] == port and begin - 100_000_000 <= time_ns <= end + 500_000_000:
            proxy.append(dict(line=n, record=row, decision=fields[3], upstream=fields[-1]))
    return dict(attachments=attachment, proxy_rows=proxy, proxy_log=site['proxy_log'],
                attachment_log=site['attachment_log'], policy_pins=site['pins'])


def _host(root, label, host, cases, *, include_attempts=False):
    archive = root / 'sealed-inputs'
    receipt = json.loads((archive / f'{host}.json').read_bytes())
    data, pins = _verified_members(archive / f'{host}.tar.gz', receipt, label)
    binding = json.loads(data['capture-binding.json'])
    health = receipt['replay']['native_source_audit']['sources']
    terminal = json.loads(data['filesystem/collector-terminal.json'])
    files = tuple(_fixed_records(data['filesystem/filesystem.raw'], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                                 decode_filesystem_open_record))
    execs = decode_trusted_successful_exec_stream(data['success/events.jsonl'])[1:-1]
    process = decode_process_sensor_stream(data['process/events.jsonl'])
    notices = _native_notices(data['notices.jsonl'], host, binding['boot_id'])
    intervals, _ = _rank_process_intervals(process, execs, notices)
    observed = []
    pids = {w['process_begin']['pid'] for case in cases for w in case['workers'] if w['host'] == host}
    if host.endswith('login'):
        pids.update(case['preparation']['begin']['pid'] for case in cases)
    connects, transfers = _source_windows(data, pids)
    site_path = root / f'site-policy-{host}.json'
    site_raw = None if host.endswith('login') else site_path.read_bytes()
    site = None if site_raw is None else json.loads(site_raw)
    preflight_raw = (root / f'preflight-{host}.json').read_bytes()
    if site is not None:
        preflight = json.loads(preflight_raw)
        if (site['boot_id'] != binding['boot_id'] or site['host'] != host
                or any(preflight['pins'].get(path) != pin for path, pin in site['pins'].items())):
            raise ValueError('site evidence disagrees with the reviewed deployment or boot')
    for case in cases:
        row = dict(job_id=case['job_id'], profile=case['profile'], workers=[])
        observed.append(row)
        if host.endswith('login'):
            prep = case['preparation']
            t0, t1 = prep['begin'], prep['end']
            if t0['boot_id'] != binding['boot_id'] or (t0['boot_id'], t0['pid'], t0['start_ticks']) != (
                    t1['boot_id'], t1['pid'], t1['start_ticks']):
                raise ValueError('login preparation lifetime mismatch')
            folder = Path(case['submission']['argv'][-1]).parent
            staged = Path(prep.get('staged_path', folder / 'view/job-inputs'))
            project = Path(prep.get('project_path', folder / 'project'))
            targets = {os.fsencode(scope / _file_name(entry['date'])) for entry in prep['inputs']
                       for scope in ((staged, project) if entry['origin'] == 'project' else (staged,))}
            scope = binding['filesystem_target_cgroup_id']
            start, end = t0['observed_boottime_ns'], t1['observed_boottime_ns']
            row['preparation_opens'] = _opens(files, pins['filesystem/filesystem.raw'], t0['pid'], scope, start, end, targets)
            row['preparation_network'] = _network_probe(t0['pid'], scope, start, end, prep,
                (decode_dynamic_dns_records(data['network-dns/events.raw']), connects, transfers, pins))
            submission = tuple(os.fsencode(arg) for arg in case['submission']['argv'])
            row['sbatch'] = [dict(pid=e.tgid, sequence=e.sequence, cgroup=e.cgroup_id) for e in execs
                             if e.observed_argv == submission and e.cgroup_id == scope and e.boot_ns > end]
            continue
        combined_windows = []
        command = case['launch']['worker']
        expected = tuple(os.fsencode(arg) for arg in command[command.index('/usr/bin/python3'):])
        for worker in (w for w in case['workers'] if w['host'] == host):
            rank = worker['rank']
            access = next(check for check in case['access_checks'] if check['rank'] == rank)
            begin, end = access['begin'], worker['process_end']
            combined_windows.append(dict(begin=begin, end=end))
            pid = worker['process_begin']['pid']
            identity = int(case['job_id']), int(worker['step_id']), rank
            linked = [e for e in execs if e.tgid == pid and e.observed_argv == expected
                      and any(start <= e.boot_ns <= begin['observed_boottime_ns'] <= end['observed_boottime_ns'] < stop
                              and key == identity for start, stop, key in intervals.get(pid, ()))]
            if (len(linked) != 1 or any(w['boot_id'] != binding['boot_id'] or w['pid'] != pid
                                      or w['start_ticks'] != begin['start_ticks']
                                      for w in (begin, end, access['end'], worker['process_begin']))):
                row['workers'].append(dict(rank=rank, pid=pid, unresolved='scientific rank has no unique verified native lifetime'))
                continue
            execution = linked[0]
            report = dict(rank=rank, pid=pid, cgroup_id=execution.cgroup_id, exec_sequence=execution.sequence)
            row['workers'].append(report)
            if include_attempts and not (
                    begin['observed_boottime_ns'] <= access['end']['observed_boottime_ns']
                    <= worker['process_begin']['observed_boottime_ns'] <= end['observed_boottime_ns']):
                report['unresolved'] = 'rank intervals out of order'
                continue
            if include_attempts and worker.get('probe_only'):
                report['policy_probe'] = _proxy_operations(pid, execution.cgroup_id, access['netns_inode'],
                    begin['observed_boottime_ns'], access['end']['observed_boottime_ns'], connects, transfers)
                continue
            targets = {os.fsencode((Path('/shared-project') if origin == 'project' else Path('/job-inputs')) / _file_name(day))
                       for day, origin in worker['input_sources'].items() if origin != 'archive'}
            start = worker['process_begin']['observed_boottime_ns']
            done = end['observed_boottime_ns']
            report['scientific_opens'] = _opens(files, pins['filesystem/filesystem.raw'], pid,
                                                 execution.cgroup_id, start, done, targets)
            for operation in report['scientific_opens']:
                mount = access['shared'] if operation['path'].startswith('/shared-project/') else access['staged']
                operation['matches_worker_view'] = (bool(mount) and operation['mount_namespace_inode'] == access['mount_namespace_inode']
                                                    and operation['mount_id'] == mount['id'])
            if include_attempts:
                report['requested_opens'] = [dict(record=n, source_sha256=pins['filesystem/filesystem.raw'],
                    path=os.fsdecode(event.input_path), mount_namespace_inode=event.mount_namespace_inode,
                    result=event.result, inode=event.inode if event.result >= 0 and event.object_enriched else None)
                    for n, event in files if event.tgid == pid and event.cgroup_id == execution.cgroup_id
                    and start <= event.entry_boot_ns <= event.exit_boot_ns <= done and event.input_path in targets]
            for name, t0, t1 in (('policy_probe', begin['observed_boottime_ns'], access['end']['observed_boottime_ns']),
                                 ('science_network', start, done)):
                report[name] = _proxy_operations(pid, execution.cgroup_id, access['netns_inode'], t0, t1, connects, transfers)
        if combined_windows:
            row['site'] = _site_rows(site, case, combined_windows)
    return dict(cases=observed, source_sha256=pins, health=health, filesystem_terminal=terminal,
                archive_sha256=receipt['archive']['sha256'], preflight_sha256=sha256(preflight_raw).hexdigest(),
                site_sha256=None if site_raw is None else sha256(site_raw).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    fixed = (args.root / 'fixed-execution.json').read_bytes()
    run = json.loads(fixed)
    cases = [case for case in json.loads(run['stdout'])['cases'] if case['job_id'] is not None]
    label = args.root.name.removeprefix('ambit-')
    result = {host: _host(args.root, label, host, cases) for host in HOSTS}
    with args.output.open('x') as stream:
        json.dump(dict(hosts=result, label=label, fixed_receipt_sha256=sha256(fixed).hexdigest()),
                  stream, indent=2, sort_keys=True)


if __name__ == '__main__':
    main()
