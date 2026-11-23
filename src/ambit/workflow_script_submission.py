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
from .schemas.workflow_launch_request import WorkflowFileReference, WorkflowScriptReference
from .workflow_command_execution import CommandEnvironment, build_command_invocation


MAX_SCRIPT_BYTES = 32768
MAX_PREPARED_BYTES = 64 * 1024 * 1024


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
    payload = _snapshot_file(workspace, reference, maximum_bytes=MAX_SCRIPT_BYTES, label="script source")
    validate_script(payload)
    return payload


def snapshot_prepared_file(workspace: Path, reference: WorkflowFileReference, *, remaining: int) -> bytes:
    """Select one input by digest without crossing the authoring boundary."""
    return _snapshot_file(workspace, reference, maximum_bytes=remaining, label="prepared file")


def _snapshot_file(workspace: Path, reference: WorkflowFileReference, *, maximum_bytes: int, label: str) -> bytes:
    descriptors: list[int] = []
    try:
        directory = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        descriptors.append(directory)
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('script workspace is not private')
        parts = PurePosixPath(reference.relative_path).parts
        for part in parts[:-1]:
            directory = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory)
            descriptors.append(directory)
        descriptor = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        descriptors.append(descriptor)
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid()
                or before.st_mode & 0o022 or before.st_size > maximum_bytes):
            raise ValueError(f'{label} is unsafe or exceeds the byte limit')
        chunks = []
        size = 0
        while size <= maximum_bytes:
            block = os.read(descriptor, min(65536, maximum_bytes + 1 - size))
            if not block:
                break
            chunks.append(block)
            size += len(block)
        after = os.fstat(descriptor)
        identity = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)
        payload = b''.join(chunks)
        if len(payload) > maximum_bytes or identity(before) != identity(after) or hashlib.sha256(payload).hexdigest() != reference.sha256:
            raise ValueError(f'{label} changed or digest disagrees')
        return payload
    except OSError as exc:
        raise ValueError(f'{label} is unavailable or unsafe') from exc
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


def step_shared_mpi_command(
    profile: CommandEnvironment, payload: bytes, *, work: Path, scratch: Path,
    ranks_per_node: int, shm_root: Path = Path('/dev/shm'),
) -> str:
    """Launch one contained MPI rank with step-local shared memory on its node.

    The host shell owns creation and cleanup. Each rank enters an independent
    contained Apptainer invocation, but all local ranks use the same scratch mount.
    A failed or interrupted step leaves its private directory for diagnosis.
    """
    return step_shared_mpi_argv(profile, ('/bin/sh', '-c', validate_script(payload), 'workflow-script'),
                                work=work, scratch=scratch, ranks_per_node=ranks_per_node, shm_root=shm_root)


def step_shared_mpi_argv(
    profile: CommandEnvironment, command: tuple[str, ...], *, work: Path, scratch: Path,
    ranks_per_node: int, shm_root: Path = Path('/dev/shm'),
    qualification_read_only_binds: tuple[str, ...] = (),
) -> str:
    """Launch the chosen executable directly inside the existing contained MPI rank."""
    if type(ranks_per_node) is not int or not 1 <= ranks_per_node <= 128:
        raise ValueError('node-local MPI rank count is invalid')
    if (not isinstance(shm_root, Path) or not shm_root.is_absolute()
            or '..' in shm_root.parts or any(ch in str(shm_root) for ch in (':', ',', '\n', '\0'))):
        raise ValueError('step shared-memory root is invalid')
    attempt_profile = replace(profile, workspace=work, scratch=scratch)
    request = WorkflowCommandRequest(argv=command,
                                     cwd='/work', stdin=b'', timeout_seconds=profile.maximum_seconds)
    argv, environment = build_command_invocation(attempt_profile, request)
    image_index = argv.index(str(profile.image))
    qualification_arguments = []
    for bind in qualification_read_only_binds:
        if not isinstance(bind, str) or not bind.endswith(':ro') or bind.count(':') != 2:
            raise ValueError('invalid fixed qualification bind')
        qualification_arguments.extend(('--bind', shlex.quote(bind)))
    arguments = [*(shlex.quote(item) for item in argv[:image_index]),
                 *qualification_arguments,
                 '--scratch', '/dev/shm', '--workdir', '"$shared"',
                 *(shlex.quote(item) for item in argv[image_index:])]
    assignments = [shlex.quote(f'{key}={value}') for key, value in sorted(environment.items())]
    for name in ('PMI_RANK', 'PMI_SIZE', 'PMI_FD', 'PMI_JOBID'):
        assignments.append(f'"APPTAINERENV_{name}=${{{name}-}}"')
    invocation = ' '.join(('/usr/bin/env', '-i', *assignments, *arguments))
    root = shlex.quote(str(shm_root))
    # Slurm's numeric identities are checked before they enter the host path.
    # The batch shell passes a fresh, shared step nonce as $1; a stale ready
    # marker cannot admit peers when rank zero refuses an existing directory.
    # Slurm's job limit bounds the completion barrier, including slow peers.
    return '\n'.join((
        'set -u',
        'for value in "${SLURM_JOB_ID-}" "${SLURM_STEP_ID-}" "${SLURM_LOCALID-}"; do',
        '  case "$value" in ""|*[!0-9]*) exit 64;; esac',
        'done',
        f'[ "$SLURM_LOCALID" -lt {ranks_per_node} ] || exit 64',
        'step_nonce=${1-}',
        'case "$step_nonce" in ""|*[!0-9a-f-]*) exit 64;; esac',
        '[ "${#step_nonce}" -eq 36 ] || exit 64',
        f'shared={root}/ambit-step-${{SLURM_JOB_ID}}-${{SLURM_STEP_ID}}',
        'if [ "$SLURM_LOCALID" -eq 0 ]; then',
        '  (umask 077; mkdir -m 700 -- "$shared") || exit 65',
        '  (umask 077; printf "%s\\n" "$step_nonce" > "$shared/ready.tmp") || exit 65',
        '  mv -- "$shared/ready.tmp" "$shared/ready" || exit 65',
        'else',
        '  wait_count=0',
        '  while [ ! -f "$shared/ready" ]; do',
        '    [ "$wait_count" -lt 60 ] || exit 66',
        '    wait_count=$((wait_count + 1))',
        '    sleep 0.5',
        '  done',
        '  IFS= read -r ready_nonce < "$shared/ready" || exit 66',
        '  [ "$ready_nonce" = "$step_nonce" ] || exit 66',
        'fi',
        '[ ! -L "$shared" ] || exit 67',
        '[ "$(stat -c %u -- "$shared")" -eq "$(id -u)" ] || exit 67',
        '[ "$(stat -c %a -- "$shared")" = 700 ] || exit 67',
        invocation,
        'rank_rc=$?',
        '(umask 077; : > "$shared/done-$SLURM_LOCALID") || exit 68',
        'if [ "$SLURM_LOCALID" -eq 0 ]; then',
        '  while :; do',
        f'    done_count=$(find "$shared" -maxdepth 1 -type f -name "done-*" | wc -l)',
        f'    [ "$done_count" -eq {ranks_per_node} ] && break',
        '    sleep 0.5',
        '  done',
        '  rm -rf -- "$shared" || exit 70',
        'fi',
        'exit "$rank_rc"',
    ))
