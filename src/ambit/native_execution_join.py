"""Corroborate native exec occurrences without permission handles or content hashes.

This is an event join, not process ancestry, immutable file identity or image
provenance. Repeated keys remain ambiguous: timestamps and list position are not
substitutes for a shared event identity. Both source inventories remain visible.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
import stat

from .schemas.process_sensor_records import ProcessEventKind, ProcessLifecycleEvent, ProcessSensorStatus
from .schemas.trusted_successful_exec import TrustedSuccessfulExecObservation, TrustedSuccessfulExecStatus
from .storage.jsonl_process_sensor_records import ProcessSensorRecord, validate_process_sensor_stream
from .storage.json_trusted_successful_exec import (
    TrustedSuccessfulExecRecord, decode_trusted_successful_exec_stream, encode_trusted_successful_exec_stream)


@dataclass(frozen=True)
class NativeExecutionJoin:
    matches: tuple[tuple[int, TrustedSuccessfulExecObservation], ...]
    unresolved_lifecycle: tuple[tuple[int, str], ...]
    unmatched_successes: tuple[TrustedSuccessfulExecObservation, ...]


def join_native_executions(*, run_id: str, process_records: Iterable[ProcessSensorRecord],
                          successful_exec_records: tuple[TrustedSuccessfulExecRecord, ...]) -> NativeExecutionJoin:
    """Retain unmatched occurrences; refuse inconsistent contexts and loss claims."""
    process = validate_process_sensor_stream(process_records)
    success = decode_trusted_successful_exec_stream(encode_trusted_successful_exec_stream(successful_exec_records))
    left, right = process[0], success[0]
    if (not isinstance(run_id, str) or not run_id or right.run_id != run_id
            or right.source_host != left.node_name or right.boot_id != left.boot_id
            or right.target_cgroup_id != left.target_cgroup_id
            or right.target_cgroup_path != left.target_cgroup_path
            or right.scope_match != left.scope_match.value):
        raise ValueError('native execution source contexts disagree')
    p_end, n_end = process[-1], success[-1]
    if (p_end.status is not ProcessSensorStatus.STOPPED
            or n_end.status is not TrustedSuccessfulExecStatus.STOPPED
            or any(getattr(p_end, key) for key in
                   ('ring_reservation_failures', 'abi_records_rejected', 'userspace_write_failures'))
            or not p_end.kernel_events_observed == p_end.ring_events_submitted
                == p_end.userspace_events_received == p_end.events_written):
        raise ValueError('native execution join requires clean source channels')
    events = [r for r in process if isinstance(r, ProcessLifecycleEvent) and r.event_kind is ProcessEventKind.EXEC]
    native = success[1:-1]
    # Context equality is not an interval or exact-cgroup-membership check.
    if any(not left.started_boot_ns <= r.boot_ns <= p_end.boot_ns
           or (right.scope_match == 'exact' and r.cgroup_id != right.target_cgroup_id) for r in native):
        raise ValueError('native execution scope or capture interval disagrees')
    left_by_key: dict[tuple, list] = defaultdict(list)
    right_by_key: dict[tuple, list] = defaultdict(list)
    for r in events:
        left_by_key[(r.common.tgid, r.event.pid, r.event.old_pid, r.common.cgroup_id, r.event.filename)].append(r)
    for r in native:
        right_by_key[(r.tgid, r.exec_pid, r.old_pid, r.cgroup_id, r.filename)].append(r)
    matched = []
    unresolved = []
    used = set()
    for key, lifecycle in left_by_key.items():
        candidates = right_by_key.get(key, [])
        if len(lifecycle) != 1 or len(candidates) > 1:
            reason = 'native-match-ambiguous'
        elif not candidates:
            reason = 'native-match-missing'
        elif lifecycle[0].event.filename_truncated or candidates[0].filename_truncated or not stat.S_ISREG(candidates[0].file_mode):
            reason = 'native-match-incomplete'
        else:
            matched.append((lifecycle[0].common.sequence, candidates[0]))
            used.add(candidates[0].sequence)
            continue
        unresolved.extend((r.common.sequence, reason) for r in lifecycle)
    return NativeExecutionJoin(tuple(sorted(matched)), tuple(sorted(unresolved)),
                               tuple(r for r in native if r.sequence not in used))
