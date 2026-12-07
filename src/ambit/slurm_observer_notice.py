"""Authenticated receipt of callback metadata, independent of workload control.

These notices are Slurm callback reports. They are not observed successful execs,
container identity, run enrollment, task outcomes, or a complete event inventory.
The receiver never replies and never invokes a workload or permission callback.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import struct
import time
from typing import Callable


SCHEMA = 'ambit.slurm-observer-notice/v0.1'
MAX_BYTES = 61440
_KEYS = frozenset({'schema_version', 'action', 'job_id', 'step_id', 'global_task_id',
    'local_task_id', 'task_pid', 'emitter_pid', 'notice_sequence', 'callback_ns',
    'clock_kind', 'argv_status', 'argv_hex', 'locally_queued_before',
    'dropped_or_uncertain_before'})
_ACTIONS = frozenset({'step-open', 'rank-fork', 'rank-entry', 'step-close', 'allocation-end'})
_UCRED = struct.Struct('=iII')  # Linux pid_t is signed; uid_t/gid_t are unsigned.


class SlurmObserverNoticeError(ValueError):
    """Unsafe/unsupported observer setup or source metadata; never a job result."""


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise SlurmObserverNoticeError('duplicate notice field')
        value[key] = item
    return value


def _integer(value: object, minimum: int, maximum: int = (1 << 64) - 1) -> bool:
    return type(value) is int and minimum <= value <= maximum


def decode_slurm_observer_notice(payload: bytes) -> dict[str, object]:
    """Validate bounded source structure without interpreting command semantics."""
    if (not isinstance(payload, bytes) or not 1 <= len(payload) <= MAX_BYTES
            or not payload.endswith(b'\n') or payload.count(b'\n') != 1):
        raise SlurmObserverNoticeError('invalid notice framing')
    try:
        value = json.loads(payload, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise SlurmObserverNoticeError('invalid notice JSON') from error
    if not isinstance(value, dict) or set(value) != _KEYS or value['schema_version'] != SCHEMA:
        raise SlurmObserverNoticeError('invalid notice schema')
    if not isinstance(value['action'], str) or value['action'] not in _ACTIONS:
        raise SlurmObserverNoticeError('invalid notice action')
    for name, minimum in (('job_id', 1), ('emitter_pid', 1), ('notice_sequence', 1),
                          ('callback_ns', 1), ('locally_queued_before', 0),
                          ('dropped_or_uncertain_before', 0)):
        if not _integer(value[name], minimum):
            raise SlurmObserverNoticeError('invalid notice identity or counter')
    if value['clock_kind'] not in ('monotonic', 'boottime'):
        raise SlurmObserverNoticeError('invalid notice clock')
    if value['locally_queued_before'] + value['dropped_or_uncertain_before'] != value['notice_sequence'] - 1:
        raise SlurmObserverNoticeError('notice counters disagree')
    if value['action'] == 'allocation-end':
        if value['step_id'] is not None:
            raise SlurmObserverNoticeError('allocation notice has a step')
    elif not _integer(value['step_id'], 0, 0xfffffff0):
        raise SlurmObserverNoticeError('invalid notice step')
    ranked = value['action'] in ('rank-fork', 'rank-entry')
    for field, minimum in (('global_task_id', 0), ('local_task_id', 0), ('task_pid', 1)):
        if (ranked and not _integer(value[field], minimum)) or (not ranked and value[field] is not None):
            raise SlurmObserverNoticeError('invalid notice rank identity')
    if value['action'] == 'rank-entry' and value['task_pid'] != value['emitter_pid']:
        raise SlurmObserverNoticeError('entry callback identity disagrees')
    status, arguments = value['argv_status'], value['argv_hex']
    if (status not in ('complete', 'not-requested', 'unavailable', 'over-limit')
            or not isinstance(arguments, list)):
        raise SlurmObserverNoticeError('invalid notice argument status')
    if value['action'] != 'rank-entry' and status != 'not-requested':
        raise SlurmObserverNoticeError('arguments reported outside rank entry')
    if value['action'] == 'rank-entry' and status == 'not-requested':
        raise SlurmObserverNoticeError('entry argument status missing')
    if status != 'complete':
        if arguments:
            raise SlurmObserverNoticeError('incomplete argv presented as complete bytes')
    else:
        if not 1 <= len(arguments) <= 256:
            raise SlurmObserverNoticeError('invalid argument count')
        total = 0
        for argument in arguments:
            if not isinstance(argument, str) or re.fullmatch(r'(?:[0-9a-f]{2})*', argument) is None:
                raise SlurmObserverNoticeError('invalid argument encoding')
            decoded = bytes.fromhex(argument)
            if b'\0' in decoded:
                raise SlurmObserverNoticeError('argument contains NUL')
            total += len(decoded) + 1
        if total > 24576:
            raise SlurmObserverNoticeError('argument byte bound exceeded')
    return value


@dataclass(frozen=True)
class SlurmObserverNoticeReceipt:
    disposition: str
    reason: str
    evidence_kind: str = 'observer-transport-only'
    delivery_completeness: str = 'not-established'
    error_type: str | None = None


def receive_slurm_observer_notice(
    receiver: socket.socket,
    retain_record: Callable[[dict[str, object]], None],
    *,
    trusted_peer_uid: int = 0,
    observed_job_id: int | None = None,
) -> SlurmObserverNoticeReceipt:
    """Receive at most one notice; authenticate from kernel credentials only.

    Production callers retain the root-only default. A supplied trusted UID is
    observer-owned test/deployment configuration, never read from notice payloads.
    Storage callbacks run in the observer, after the sender has already continued.
    """
    if (not all(hasattr(socket, name) for name in ('SO_PASSCRED', 'SCM_CREDENTIALS', 'MSG_DONTWAIT'))
            or receiver.family != socket.AF_UNIX
            or receiver.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_DGRAM
            or receiver.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) != 1
            or (observed_job_id is not None and not _integer(observed_job_id, 0, (1 << 32) - 1))
            or not _integer(trusted_peer_uid, 0, (1 << 32) - 1) or not callable(retain_record)):
        raise SlurmObserverNoticeError('receiver lacks authenticated local datagram setup')
    try:
        raw, ancillary, flags, _address = receiver.recvmsg(
            MAX_BYTES, socket.CMSG_SPACE(_UCRED.size), socket.MSG_DONTWAIT)
    except BlockingIOError:
        return SlurmObserverNoticeReceipt('no-data', 'queue-empty')
    except OSError:
        return SlurmObserverNoticeReceipt('receive-failed', 'socket-read-failed')
    if flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC):
        return SlurmObserverNoticeReceipt('rejected', 'truncated-datagram-or-credentials')
    credentials = [data for level, kind, data in ancillary
                   if level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS]
    if len(credentials) != 1 or len(credentials[0]) != _UCRED.size:
        return SlurmObserverNoticeReceipt('rejected', 'kernel-credentials-missing')
    pid, uid, gid = _UCRED.unpack(credentials[0])
    if pid < 1 or uid != trusted_peer_uid:
        return SlurmObserverNoticeReceipt('rejected', 'untrusted-peer')
    try:
        notice = decode_slurm_observer_notice(raw)
    except SlurmObserverNoticeError:
        return SlurmObserverNoticeReceipt('rejected', 'invalid-notice')
    if notice['emitter_pid'] != pid:
        return SlurmObserverNoticeReceipt('rejected', 'emitter-peer-disagreement')
    if observed_job_id is not None and notice['job_id'] != observed_job_id:
        return SlurmObserverNoticeReceipt('out-of-scope', 'job-outside-observed-scope')
    try:
        record = dict(schema_version='ambit.slurm-observer-receipt/v0.1',
            source_host=os.uname().nodename,
            boot_id=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
            received_boottime_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME),
            peer={'pid': pid, 'uid': uid, 'gid': gid},
            raw_notice_hex=raw.hex(), raw_notice_sha256=hashlib.sha256(raw).hexdigest(),
            notice=notice, evidence_kind='authenticated-local-peer-callback-report',
            source_implementation_identity='not-established',
            emitter_lifetime_join='not-established', run_attribution='not-established',
            delivery_completeness='not-established', successful_execution_established=False)
    except Exception as error:
        return SlurmObserverNoticeReceipt('context-failed', 'receiver-context-unavailable',
                                           error_type=type(error).__name__[:128])
    try:
        retain_record(record)
    except Exception as error:
        # Partial storage is possible; there is deliberately no success upgrade,
        # sender reply, mutation retry or callback into workload lifecycle code.
        return SlurmObserverNoticeReceipt('storage-failed', 'retention-failed',
                                           error_type=type(error).__name__[:128])
    return SlurmObserverNoticeReceipt('retained', 'record-callback-completed')
