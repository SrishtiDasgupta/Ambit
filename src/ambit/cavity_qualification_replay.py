"""Attribute scientific PETSc seed opens in sealed fixed qualification captures."""

from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path

from .filesystem_sensor_abi import FILESYSTEM_SENSOR_RECORD_BYTES_V01, decode_filesystem_open_record
from .schemas.process_sensor_records import ExitEvent, ForkEvent, ProcessLifecycleEvent
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream
from .storage.jsonl_process_sensor_records import decode_process_sensor_stream
from .worker_profile_replay import (HOSTS, _ancestors, _fixed_records, _native_notices, _open_receipt,
                                    _rank_process_intervals, _verified_members)


def _opens(records, pin, pid, cgroup, begin, end, paths):
    return [_open_receipt(i, row, pin) for i, row in records
            if row.tgid == pid and row.cgroup_id == cgroup and begin <= row.entry_boot_ns <= row.exit_boot_ns <= end
            and (row.input_path in paths or row.resolved_path in paths) and row.result >= 0 and row.object_enriched]


def _host(root, host, cases, sealed_directory, *, include_worker_probes=False):
    label = root.name.removeprefix('ambit-')
    sealed = root / sealed_directory
    receipt = json.loads((sealed / f'{host}.json').read_bytes())
    raw, pins = _verified_members(sealed / f'{host}.tar.gz', receipt, label)
    binding = json.loads(raw['capture-binding.json'])
    process = decode_process_sensor_stream(raw['process/events.jsonl'])
    execs = decode_trusted_successful_exec_stream(raw['success/events.jsonl'])[1:-1]
    notices = _native_notices(raw['notices.jsonl'], host, binding['boot_id'])
    rank_intervals, _ = _rank_process_intervals(process, execs, notices)
    births, exits = defaultdict(list), defaultdict(list)
    for row in process:
        if not isinstance(row, ProcessLifecycleEvent):
            continue
        if isinstance(row.event, ForkEvent):
            births[row.event.child_pid].append(row)
        if isinstance(row.event, ExitEvent):
            exits[row.event.pid].append(row.common.boot_ns)
    fs = tuple(_fixed_records(raw['filesystem/filesystem.raw'], FILESYSTEM_SENSOR_RECORD_BYTES_V01,
                             decode_filesystem_open_record))
    fs_pin = pins['filesystem/filesystem.raw']
    results = []
    for case in cases:
        result = dict(case=case['case'], job_id=case['job_id'], scientific_ranks=[], preparation_opens=[])
        results.append(result)
        if host.endswith('login'):
            prep = case.get('preparation')
            if prep is None:
                result['unresolved_preparation'] = 'missing preparation witness'
                continue
            t0, t1 = prep['begin'], prep['end']
            pid, begin, end = t0['pid'], t0['boot_ns'], t1['boot_ns']
            ancestors = _ancestors(pid, begin, births, exits)
            ending_ancestors = _ancestors(pid, end, births, exits)
            scope = binding['filesystem_target_cgroup_id']
            if (t0['boot_id'] != binding['boot_id'] or t0['boot_id'] != t1['boot_id'] or pid != t1['pid']
                    or not ancestors or not ending_ancestors or ancestors[0][:2] != ending_ancestors[0][:2]):
                result['unresolved_preparation'] = 'missing continuous preparation lifetime'
                continue
            if include_worker_probes:
                result['preparation_process'] = dict(pid=pid, cgroup_id=scope, host=host,
                                                     boot_id=binding['boot_id'], birth_boot_ns=ancestors[0][1])
            result['preparation_opens'] = _opens(fs, fs_pin, pid, scope, begin, end,
                                                  set(map(os.fsencode, prep['copy'] or ())))
            argv = tuple(os.fsencode(arg) for arg in case['launch']['sbatch'])
            result['submissions'] = [dict(pid=e.tgid, record=e.sequence) for e in execs
                                     if e.observed_argv == argv and e.cgroup_id == scope and e.boot_ns > end
                                     and any(p == pid for p, _, _ in _ancestors(e.tgid, e.boot_ns, births, exits))]
            continue

        expected = tuple(map(os.fsencode, case['scientific_argv']))
        seed_paths = {b'/job-inputs/seed.petsc', b'/shared-project/seed.petsc'}
        for view in (view for view in case.get('views', ()) if view['host'] == host):
            identity = int(case['job_id']), 0, view['rank']
            pid = view['pid']
            anchors = [n for n in notices if (n['job_id'], n['step_id'], n['global_task_id']) == identity]
            candidates = [(execution, start, stop) for execution in execs
                          if execution.tgid == pid and execution.observed_argv == expected
                          for start, stop, key in rank_intervals[pid]
                          if key == identity and start <= view['pre_exec_ns'] <= execution.boot_ns < stop]
            row = dict(rank=view['rank'], pid=pid, host=host, step=0)
            result['scientific_ranks'].append(row)
            if len(candidates) != 1 or len(anchors) != 1 or view['boot_id'] != binding['boot_id']:
                row['unresolved'] = 'no unique authenticated rank and native scientific exec'
                continue
            execution, start, stop = candidates[0]
            row.update(exec_record=execution.sequence, notice_record=anchors[0]['notice_sequence'], cgroup_id=execution.cgroup_id)
            operations = _opens(fs, fs_pin, pid, execution.cgroup_id, execution.boot_ns, stop, seed_paths)
            for op in operations:
                mount = view['shared'] if op['path'].startswith('/shared-project/') else view['stage']
                op['verified_mount'] = (mount is not None and op['mount_id'] == mount['id']
                                        and op['mount_namespace_inode'] == view['mount_namespace_inode'])
            row['seed_opens'] = operations
            if include_worker_probes:
                row['process_lifetime'] = dict(boot_id=binding['boot_id'], start_boot_ns=start, end_boot_ns=stop)
                probe_paths = {b'/job-inputs/stage-marker', b'/shared-project/visibility-witness'}
                project = case.get('input_objects', {}).get('project')
                if project:
                    probe_paths.add(os.fsencode(Path(project['path']).parent / 'visibility-witness'))
                probe_execs = [e for e in execs if e.tgid == pid and e.cgroup_id == execution.cgroup_id
                    and start <= e.boot_ns <= view['pre_exec_ns'] and e.observed_argv is not None
                    and e.observed_argv[:4] == (b'/usr/bin/python3', b'-I', b'-B', b'/contract/worker.py')]
                if len(probe_execs) == 1:
                    probe = probe_execs[0]
                    row['probe_exec_record'] = probe.sequence
                    row['probe_opens'] = [dict(**_open_receipt(i, event, fs_pin), result=event.result,
                                              object_enriched=event.object_enriched)
                        for i, event in fs if event.tgid == pid and event.cgroup_id == execution.cgroup_id
                        and probe.boot_ns <= event.entry_boot_ns <= event.exit_boot_ns <= view['pre_exec_ns']
                        and event.input_path in probe_paths]
                else:
                    row['unresolved_probe'] = 'no unique native worker mount-check exec in the rank lifetime'

    return dict(cases=results, source_sha256=pins, archive_sha256=receipt['archive']['sha256'],
                coverage=receipt['replay'].get('coverage', 'all-native-sources'),
                source_health=receipt['replay']['native_source_audit']['sources'],
                filesystem_terminal=json.loads(raw['filesystem/collector-terminal.json']))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--selected-sources', action='store_true')
    args = parser.parse_args()
    fixed = (args.root / 'fixed-execution.json').read_bytes()
    cases = json.loads(json.loads(fixed)['stdout'])['cases']
    sealed_directory = 'selected-inputs' if args.selected_sources else 'sealed-inputs'
    results = {host: _host(args.root, host, cases, sealed_directory) for host in HOSTS}
    with args.output.open('x') as stream:
        json.dump(dict(hosts=results, receipt_sha256=sha256(fixed).hexdigest()), stream, indent=2, sort_keys=True)


if __name__ == '__main__':
    main()
