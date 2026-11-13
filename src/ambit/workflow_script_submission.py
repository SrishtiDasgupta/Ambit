"""Workload-neutral script snapshots and isolated rank command construction.

These are execution-adapter inputs, never evidence of successful native execution.
The caller owns Slurm allocation, state, output retention and explicit retries.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath
import shlex
import stat
from dataclasses import replace

from .schemas.workflow_command_request import WorkflowCommandRequest
from .schemas.workflow_launch_request import WorkflowScriptReference
from .workflow_command_execution import CommandEnvironment, build_command_invocation


MAX_SCRIPT_BYTES = 32768


def validate_script(payload: bytes) -> str:
    """Require a bounded UTF-8 POSIX shell program; never rewrite its contents."""
    if not isinstance(payload, bytes) or not 0 < len(payload) <= MAX_SCRIPT_BYTES or b'\0' in payload:
        raise ValueError('script bytes are invalid or exceed the submission limit')
    try:
        return payload.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ValueError('script is not UTF-8') from exc


def snapshot_script(workspace: Path, reference: WorkflowScriptReference) -> bytes:
    """Read through directory descriptors; refuse links, races and stale digests."""
    descriptors: list[int] = []
    try:
        directory = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.append(directory)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('script workspace is not private')
        parts = PurePosixPath(reference.path).parts[2:]
        for part in parts[:-1]:
            directory = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            descriptors.append(directory)
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        descriptors.append(descriptor)
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                or before.st_mode & 0o022 or before.st_size > MAX_SCRIPT_BYTES):
            raise ValueError('script source is unsafe or too large')
        chunks = []
        size = 0
        while size <= MAX_SCRIPT_BYTES:
            block = os.read(descriptor, min(8192, MAX_SCRIPT_BYTES + 1 - size))
            if not block:
                break
            chunks.append(block)
            size += len(block)
        after = os.fstat(descriptor)
        identity = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
        payload = b''.join(chunks)
        validate_script(payload)
        if identity(before) != identity(after) or hashlib.sha256(payload).hexdigest() != reference.sha256:
            raise ValueError('script source changed or digest disagrees')
        return payload
    except OSError as exc:
        raise ValueError('script source is unavailable or unsafe') from exc
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def script_container_command(profile: CommandEnvironment, payload: bytes, *, work: Path, scratch: Path) -> str:
    """Build the rank-local shell command; only the container evaluates the script.

    Attempt data is separate from scheduler receipts and the authoring workspace.
    PMI2 metadata is the only inherited runtime context. MPI/Apptainer descriptor
    and mount behavior require native qualification; no host fallback is emitted.
    """
    text = validate_script(payload)
    attempt_profile = replace(profile, workspace=work, scratch=scratch)
    request = WorkflowCommandRequest(argv=('/bin/sh', '-c', text, 'workflow-script'),
                                     cwd='/work', stdin=b'', timeout_seconds=profile.maximum_seconds)
    argv, environment = build_command_invocation(attempt_profile, request)
    assignments = [shlex.quote(f'{key}={value}') for key, value in sorted(environment.items())]
    # Names are fixed here, values are double-quoted data evaluated in the rank
    # shell, after srun has installed its PMI2 context. No caller env is copied.
    for name in ('PMI_RANK', 'PMI_SIZE', 'PMI_FD', 'PMI_JOBID'):
        assignments.append(f'"APPTAINERENV_{name}=${{{name}-}}"')
    return ' '.join(('/usr/bin/env', '-i', *assignments, *(shlex.quote(item) for item in argv)))
