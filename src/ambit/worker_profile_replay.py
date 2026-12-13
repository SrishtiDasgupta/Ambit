"""Replay the sealed evidence of the fixed LAMMPS worker-profile qualification."""

from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import re
import struct
import tarfile

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .network_dns_dynamic_capture import decode_dynamic_dns_records, parse_query
from .network_socket_operation_v03 import NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03
from .network_socket_record_decoder import (
    NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04, decode_network_socket_record, socket_record_bytes,
)
from .schemas.network_sensor_records import NetworkOperation, NetworkTransport
from .schemas.process_sensor_records import ExecEvent, ExitEvent, ForkEvent, ProcessLifecycleEvent
from .slurm_observer_notice import decode_slurm_observer_notice
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_network_sensor_records import decode_network_sensor_record
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream


HOSTS = ('white-lion-login', *(f'white-lion-node{n}' for n in range(4, 8)))
_SOCKET_HEADER = struct.Struct('<HHIQQQQIIII')  # Same PID/TGID header in both admitted ABIs.


def _verified_members(path: Path, receipt: dict, label: str) -> tuple[dict[str, bytes], dict[str, str]]:
    archive_pin = receipt['archive']
    payload = path.read_bytes()
    if len(payload) != archive_pin['bytes'] or sha256(payload).hexdigest() != archive_pin['sha256']:
        raise ValueError('sealed transport hash disagrees')
    scopes = {f'obs-replay-{label}': archive_pin['replay_manifest_sha256'],
              f'obs-live-{label}/notices': archive_pin['notices_manifest_sha256']}
    data, pins = {}, {}
    with tarfile.open(path) as archive:
        for root, expected in scopes.items():
            manifest = archive.extractfile(f'{root}/SHA256SUMS').read()
            if sha256(manifest).hexdigest() != expected:
                raise ValueError('sealed source manifest hash disagrees')
            for line in manifest.decode().splitlines():
                digest, name = line.split('  ', 1)
                member = archive.getmember(f'{root}/{name}')
                if not member.isfile() or '..' in Path(name).parts or name.startswith('/') or name in data:
                    raise ValueError('unexpected sealed member')
                raw = archive.extractfile(member).read()
                if digest != sha256(raw).hexdigest():
                    raise ValueError('sealed source member hash disagrees')
                data[name], pins[name] = raw, digest
    return data, pins


def _fixed_records(raw: bytes, width: int, decoder):
    if len(raw) % width:
        raise ValueError('partial native frame')
    for offset in range(0, len(raw), width):
        yield offset // width + 1, decoder(raw[offset:offset + width])


def _socket_records_for_pids(raw: bytes, width: int, pids: set[int] | None):
    versions = {NETWORK_SOCKET_OPERATION_RECORD_BYTES_V03: 3, NETWORK_SOCKET_OPERATION_RECORD_BYTES_V04: 4}
    if width not in versions or len(raw) % width:
        raise ValueError('invalid selected socket source width')
    for ordinal, offset in enumerate(range(0, len(raw), width), 1):
        version, _, actual_width, *identity = _SOCKET_HEADER.unpack_from(raw, offset)
        if version != versions[width] or actual_width != width:
            raise ValueError('native socket header disagrees with selected source')
        if pids is None or identity[-1] in pids:
            yield ordinal, decode_network_socket_record(raw[offset:offset + width])


def _ancestors(pid: int, when: int, births: dict, exits: dict) -> tuple[tuple[int, int, int], ...]:
    """Follow live fork parent links using their observation time on this boot."""
    lineage = []
    visited = set()
    while pid > 1 and pid not in visited:
        visited.add(pid)
        birth = max((event for event in births[pid] if event.common.boot_ns <= when),
                    key=lambda event: event.common.boot_ns, default=None)
        if birth is None or any(birth.common.boot_ns <= now < when for now in exits[pid]):
            break
        lineage.append((pid, birth.common.boot_ns, when))
        pid, when = birth.event.parent_pid, birth.common.boot_ns
    return tuple(lineage)


def _native_notices(data: bytes, host: str, boot: str) -> list[dict]:
    notices = []
    for line in data.splitlines():
        item = json.loads(line)
        value = item['notice']
        if value['action'] != 'rank-entry':
            continue
        raw = bytes.fromhex(item['raw_notice_hex'])
        if (sha256(raw).hexdigest() != item['raw_notice_sha256'] or value != decode_slurm_observer_notice(raw)
                or item['source_host'] != host or item['boot_id'] != boot or item['peer']['uid'] != 0
                or item['peer']['pid'] != value['task_pid'] or value['clock_kind'] != 'boottime'):
            raise ValueError('invalid native rank evidence')
        notices.append(value)
    return notices


def _rank_process_intervals(process, execs, notices, *, live_proofs=None):
    """Propagate authenticated rank identity through forks and proven Linux exec handovers."""
    events = sorted((row for row in process if isinstance(row, ProcessLifecycleEvent)),
                    key=lambda row: (row.common.boot_ns, row.common.sequence))
    births, exits, natives = defaultdict(list), defaultdict(list), defaultdict(list)
    for row in events:
        if isinstance(row.event, ForkEvent):
            births[row.event.child_pid].append(row)
        if isinstance(row.event, ExitEvent):
            exits[row.event.pid].append(row.common.boot_ns)
    for row in execs:
        if row.exec_pid != row.old_pid and not row.filename_truncated:
            natives[row.exec_pid, row.old_pid, row.cgroup_id, row.filename].append(row)
    roots, root_notices = {}, {}
    for notice in notices:
        pid, callback = notice['task_pid'], notice['callback_ns']
        birth = max((row for row in births[pid] if row.common.boot_ns <= callback),
                    key=lambda row: row.common.boot_ns, default=None)
        if birth is None or any(birth.common.boot_ns <= end < callback for end in exits[pid]):
            continue
        key = birth.common.sequence
        rank = notice['job_id'], notice['step_id'], notice['global_task_id']
        if key in roots and roots[key] != rank:
            raise ValueError('rank fork has conflicting notices')
        roots[key] = rank
        root_notices[key] = notice

    active, departed = {}, {}
    proof, departed_proof = {}, {}
    intervals, handovers = defaultdict(list), []
    for row in events:
        at, sequence, cgroup = row.common.boot_ns, row.common.sequence, row.common.cgroup_id
        transition = row.event
        if isinstance(transition, ForkEvent):
            child = transition.child_pid
            active.pop(child, None)
            departed.pop(child, None)
            rank = roots.get(sequence, active.get(transition.parent_pid, (0, None))[1])
            if rank is not None:
                active[child] = (at, rank)
                if live_proofs is not None:
                    if sequence in roots:
                        notice = root_notices[sequence]
                        parent_proof = (("notices.jsonl", {"task_pid": child, "callback_ns": notice["callback_ns"]}),)
                    else:
                        parent_proof = proof[transition.parent_pid]
                    proof[child] = parent_proof + (("process/events.jsonl", {"ordinal": sequence}),)
        elif isinstance(transition, ExitEvent):
            life = active.pop(transition.pid, None)
            if life is not None:
                intervals[transition.pid].append((life[0], at, life[1]))
                departed[transition.pid] = (at, life[1], cgroup)
                if live_proofs is not None:
                    departed_proof[transition.pid] = proof[transition.pid] + (("process/events.jsonl", {"ordinal": sequence}),)
        elif isinstance(transition, ExecEvent) and transition.pid != transition.old_pid:
            leader = departed.pop(transition.pid, None)
            prior = active.pop(transition.old_pid, None)
            incumbent = active.pop(transition.pid, None)
            observed = natives[transition.pid, transition.old_pid, cgroup, transition.filename]
            if (prior is None or leader is None or incumbent is not None or transition.filename_truncated
                    or len(observed) != 1 or observed[0].boot_ns < at
                    or leader[1:] != (prior[1], cgroup) or leader[0] >= at or row.common.tgid != transition.pid):
                continue
            intervals[transition.old_pid].append((prior[0], at, prior[1]))
            active[transition.pid] = (at, prior[1])
            if live_proofs is not None:
                previous = departed_proof[transition.pid]
                inherited = tuple(ref for ref in proof[transition.old_pid] if ref not in previous)
                proof[transition.pid] = (*previous, *inherited,
                                         ("process/events.jsonl", {"ordinal": sequence}),
                                         ("success/events.jsonl", {"ordinal": observed[0].sequence}))
            handovers.append(dict(rank=prior[1], old_pid=transition.old_pid, pid=transition.pid,
                                   process_sequence=sequence, native_exec_sequence=observed[0].sequence))
    if live_proofs is not None and events:
        # Keep right-censored lifetimes separate from the closed rank intervals.
        through = events[-1].common.boot_ns
        for pid, (start, rank) in active.items():
            live_proofs[pid] = start, through, rank, proof[pid]
    return intervals, handovers


def _target_file(record, targets: set[bytes]) -> bool:
    return record.result >= 0 and record.object_enriched and record.input_path in targets


def _open_receipt(ordinal, record, pin):
    return dict(record=ordinal, source_sha256=pin, pid=record.tgid, cgroup_id=record.cgroup_id,
                path=os.fsdecode(record.input_path), resolved_path=os.fsdecode(record.resolved_path),
                write=bool(record.flags & 3), inode=record.inode, mount_id=record.mount_id,
                mount_namespace_inode=record.mount_namespace_inode,
                device=[record.device_major, record.device_minor])


def _is_probe_image(execution):
    return execution.observed_argv is not None and any(
        arg in (b'/job-inputs/probe.py', b'/inputs/worker-probe.py') for arg in execution.observed_argv)


def _network_probe(pid, cgroup, begin, end, archive, source_rows, *, namespace=None):
    dns_rows, connects, transfers, pins = source_rows
    names = {b'www.ncei.noaa.gov', b'www.ncei.noaa.gov.'}
    addresses = set(archive.get('address_candidates', ()))
    matching_dns = {1: [], 2: [], 3: []}
    for ordinal, packet in enumerate(dns_rows, 1):
        if (packet.tgid != pid or packet.cgroup_id != cgroup
                or not begin <= packet.query_boot_ns <= packet.response_boot_ns <= end):
            continue
        if not packet.query_truncated and parse_query(packet.query_payload).query_name.lower() in names:
            matching_dns[packet.record_type].append(ordinal)
    sockets = []
    for ordinal, conn in connects:
        peer = conn.remote_endpoint
        if (conn.operation is not NetworkOperation.CONNECT or conn.transport is not NetworkTransport.TCP
                or conn.result_errno not in (0, 115)
                or peer is None or peer.port != 443 or peer.address.decode('ascii') not in addresses
                or conn.tgid != pid or conn.cgroup_id != cgroup
                or (namespace is not None and conn.network_namespace_inode != namespace)
                or not begin <= conn.entry_boot_ns <= conn.exit_boot_ns <= end):
            continue
        observed = [dict(record=n, direction=t.operation.value, bytes=t.bytes_transferred) for n, t in transfers
                    if t.tgid == conn.tgid and t.cgroup_id == conn.cgroup_id and t.socket_cookie == conn.socket_cookie
                    and t.network_namespace_inode == conn.network_namespace_inode and t.result_errno == 0
                    and t.transport is NetworkTransport.TCP
                    and t.operation in (NetworkOperation.SEND, NetworkOperation.RECEIVE) and (t.bytes_transferred or 0) > 0
                    and conn.exit_boot_ns <= t.entry_boot_ns <= t.exit_boot_ns <= end]
        sockets.append(dict(connect_record=ordinal, cookie=conn.socket_cookie,
                            namespace=conn.network_namespace_inode, peer=peer.address.decode('ascii'),
                            connect_errno=conn.result_errno, positive_transfers=observed))
    return dict(pid=pid, dns_responses=matching_dns[1],
                dns_failed_calls=matching_dns[2], dns_wire_queries=matching_dns[3], sockets=sockets,
                source_sha256={path: pins[path] for path in ('network-dns/events.raw', 'network-connect/events.raw', 'network-transfer/events.raw')})


def _worker_probe_execution(execution, view, rows, source_rows):
    """Bind a probe to the same process as its following application exec."""
    begin, end = view['opened_from_boot_ns'], view['pre_exec_boot_ns']
    probe_rows = [row for row in rows if row.tgid == execution.tgid and row.cgroup_id == execution.cgroup_id
                  and row.boot_ns <= begin and _is_probe_image(row)]
    if len(probe_rows) != 1 or not begin <= end <= execution.boot_ns:
        return None
    return dict(exec_record=probe_rows[0].sequence, **_network_probe(
        execution.tgid, execution.cgroup_id, begin, end, view['archive'], source_rows,
        namespace=view['netns_inode']))


def _host(label: str, host: str, root: Path, cases: list) -> dict:
    archive_root = root / 'sealed-inputs'
    receipt = json.loads((archive_root / f'{host}.json').read_bytes())
    data, pins = _verified_members(archive_root / f'{host}.tar.gz', receipt, label)
    binding = json.loads(data['capture-binding.json'])
    profile = json.loads(data['capture-profile.json'])
    terminal = json.loads(data['filesystem/collector-terminal.json'])
    source_health = {source: row['status'] for source, row in receipt['replay']['native_source_audit']['sources'].items()}
    process = decode_process_sensor_stream(data['process/events.jsonl'])
    execs = decode_trusted_successful_exec_stream(data['success/events.jsonl'])[1:-1]
    filesystem = tuple(_fixed_records(data['filesystem/filesystem.raw'], FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record))
    births, exits = defaultdict(list), defaultdict(list)
    for record in process:
        if not isinstance(record, ProcessLifecycleEvent):
            continue
        if isinstance(record.event, ForkEvent):
            births[record.event.child_pid].append(record)
        if isinstance(record.event, ExitEvent):
            exits[record.event.pid].append(record.common.boot_ns)
    notices = _native_notices(data['notices.jsonl'], host, binding['boot_id'])
    rank_intervals, handovers = _rank_process_intervals(process, execs, notices)
    probe_pids = {execution.tgid for execution in execs if _is_probe_image(execution)}
    if host == 'white-lion-login':
        probe_pids.update(case['preparation']['begin']['pid'] for case in cases)

    def sockets(role):
        context = decode_network_sensor_record(data[role + '/context.jsonl'])
        return tuple(_socket_records_for_pids(data[role + '/events.raw'], socket_record_bytes(context), probe_pids))

    network_sources = (decode_dynamic_dns_records(data['network-dns/events.raw']),
                       sockets('network-connect'), sockets('network-transfer'), pins)
    rows = []
    fs_pin = pins['filesystem/filesystem.raw']
    for case in cases:
        launch = case['launch']
        jid = int(case['job_id'])
        observed = dict(case=case['case'], job_id=jid, science_ranks=[], checker_ranks=[], preparation=[])
        rows.append(observed)
        if host == 'white-lion-login':
            prep = case['preparation']
            begin, end = prep['begin'], prep['end']
            if begin['pid'] != end['pid'] or begin['boot_id'] != end['boot_id'] or begin['boot_id'] != binding['boot_id']:
                raise ValueError('preparation witness disagrees with the observer boot')
            start_ns, end_ns = begin['observed_boot_ns'], end['observed_boot_ns']
            pid, cgroup = begin['pid'], binding['filesystem_target_cgroup_id']
            before = _ancestors(pid, start_ns, births, exits)
            after = _ancestors(pid, end_ns, births, exits)
            if not before or not after or before[0][:2] != after[0][:2]:
                observed['preparation_probe'] = dict(unresolved='native process lifetime does not span preparation')
            else:
                observed['preparation_probe'] = _network_probe(pid, cgroup, start_ns, end_ns,
                                                               prep['archive'], network_sources)
            copy = prep['copy']
            targets = {os.fsencode(copy[key]) for key in ('from', 'to')} if copy else set()
            observed['preparation'] = [_open_receipt(i, r, fs_pin) for i, r in filesystem
                if r.tgid == begin['pid'] and r.cgroup_id == binding['filesystem_target_cgroup_id']
                and begin['observed_boot_ns'] <= r.entry_boot_ns <= r.exit_boot_ns <= end['observed_boot_ns']
                and _target_file(r, targets)]
            sbatch = launch['sbatch']
            sbatch_argv = tuple(os.fsencode(arg) for arg in sbatch[sbatch.index('/usr/bin/sbatch'):])
            observed['submissions'] = [dict(pid=e.tgid, exec_record=e.sequence, cgroup_id=e.cgroup_id,
                source_sha256=pins['success/events.jsonl']) for e in execs if e.observed_argv == sbatch_argv
                and e.cgroup_id == binding['filesystem_target_cgroup_id'] and e.boot_ns > end['observed_boot_ns']
                and any(pid == begin['pid'] for pid, _, _ in _ancestors(e.tgid, e.boot_ns, births, exits))]
        science = launch['science_argv']
        checkpoint = science[science.index('-var') + 2]
        for step, name, args, targets in ((0, 'science_ranks', science, (checkpoint,)),
                                          (1, 'checker_ranks', launch['checker_argv'], ('final.restart', '/work/final.restart'))):
            expected = tuple(os.fsencode(arg) for arg in args)
            for rank in (n for n in notices if n['job_id'] == jid and n['step_id'] == step):
                candidates = [e for e in execs if e.observed_argv == expected and any(
                    birth <= e.boot_ns < until and identity == (jid, step, rank['global_task_id'])
                    for birth, until, identity in rank_intervals[e.tgid])]
                if len(candidates) != 1:
                    observed[name].append(dict(rank=rank['global_task_id'], notice_pid=rank['task_pid'],
                        notice_sequence=rank['notice_sequence'], unresolved=f'{len(candidates)} matching application execs'))
                    continue
                execution = candidates[0]
                end = min((at for at in exits[execution.tgid] if execution.boot_ns < at), default=None)
                if end is None:
                    observed[name].append(dict(rank=rank['global_task_id'], unresolved='missing process exit'))
                    continue
                opens = [_open_receipt(i, record, fs_pin) for i, record in filesystem
                    if execution.tgid == record.tgid and execution.cgroup_id == record.cgroup_id
                    and execution.boot_ns <= record.entry_boot_ns <= record.exit_boot_ns <= end
                    and _target_file(record, set(map(os.fsencode, targets)))]
                row = dict(rank=rank['global_task_id'], notice_pid=rank['task_pid'], notice_sequence=rank['notice_sequence'],
                    exec_record=execution.sequence, pid=execution.tgid, cgroup_id=execution.cgroup_id, checkpoint_opens=opens,
                    executable_source_sha256=pins['success/events.jsonl'], process_source_sha256=pins['process/events.jsonl'],
                    notice_source_sha256=pins['notices.jsonl'])
                if step == 0:
                    view = next((view for view in case['effective_worker_views'] if view['rank'] == rank['global_task_id'] and view['host'] == host), None)
                    row['probe'] = None if view is None else _worker_probe_execution(execution, view, execs, network_sources)
                observed[name].append(row)
    return dict(filesystem_scope=profile['filesystem_capture_cgroup'], source_health=source_health,
                filesystem_terminal=terminal, cases=rows, handovers=handovers, archive_sha256=receipt['archive']['sha256'])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'ambit-worker-profiles-[a-z0-9-]{1,20}', args.run.name):
        raise ValueError('invalid fixed qualification directory')
    fixed = json.loads((args.run / 'fixed-execution.json').read_bytes())
    if fixed['rc'] != 0:
        raise ValueError('fixed run did not preserve a complete result matrix')
    cases = json.loads(fixed['stdout'])['cases']
    rows = {host: _host(args.run.name.removeprefix('ambit-'), host, args.run, cases) for host in HOSTS}
    with args.output.open('x') as stream:
        json.dump(dict(label=args.run.name, hosts=rows), stream, indent=2, sort_keys=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
