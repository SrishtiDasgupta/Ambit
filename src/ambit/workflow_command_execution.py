"""Bounded command execution in an explicitly configured Apptainer environment.

This is an execution adapter, not a sensor or proof of isolation. Native escape
controls must qualify each deployed runtime/profile. There is no host fallback.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .schemas.workflow_command_request import WorkflowCommandRequest


SCHEMA = 'ambit.workflow-command-environment/v0.1'
COMMAND_TIMEOUT_REJECTION_SCHEMA_V01 = 'ambit.workflow-command-timeout-rejection/v0.1'
_DIGEST = re.compile(r'^[0-9a-f]{64}$')


class CommandTimeoutLimitError(ValueError):
    """A command requested more time than the pinned environment permits."""


def _path(value: Path) -> None:
    if (not isinstance(value, Path) or not value.is_absolute() or str(value) == '/'
            or any(ch in str(value) for ch in (':', ',', '\0', '\n'))
            or '..' in value.parts):
        raise ValueError('command environment path is invalid')


def _digest(value: str) -> None:
    if not isinstance(value, str) or _DIGEST.fullmatch(value) is None:
        raise ValueError('command environment digest is invalid')


@dataclass(frozen=True)
class ReadOnlyCommandFile:
    source: Path
    sha256: str
    destination: str

    def __post_init__(self) -> None:
        _path(self.source)
        _digest(self.sha256)
        path = PurePosixPath(self.destination)
        if (path.as_posix() != self.destination or '..' in path.parts
                or not any(self.destination.startswith(root + '/') for root in ('/inputs', '/checker', '/job'))
                or any(ch in self.destination for ch in (':', ',', '\0', '\n'))):
            raise ValueError('read-only mount destination is invalid')


@dataclass(frozen=True)
class CommandEnvironment:
    run_id: str
    runtime: Path
    runtime_sha256: str
    image: Path
    image_sha256: str
    workspace: Path
    scratch: Path
    read_only_files: tuple[ReadOnlyCommandFile, ...]
    maximum_seconds: int
    maximum_output_bytes: int

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or re.fullmatch(r'[a-z][a-z0-9_.:-]*', self.run_id) is None:
            raise ValueError('command environment run identity is invalid')
        for path in (self.runtime, self.image, self.workspace, self.scratch):
            _path(path)
        _digest(self.runtime_sha256)
        _digest(self.image_sha256)
        if (type(self.maximum_seconds) is not int or not 1 <= self.maximum_seconds <= 86400
                or type(self.maximum_output_bytes) is not int
                or not 1 <= self.maximum_output_bytes <= 262144):
            raise ValueError('command execution limits are invalid')
        if (not isinstance(self.read_only_files, tuple) or not self.read_only_files
                or len(self.read_only_files) > 128
                or any(not isinstance(item, ReadOnlyCommandFile) for item in self.read_only_files)):
            raise ValueError('read-only files are invalid')
        destinations = [PurePosixPath(item.destination) for item in self.read_only_files]
        if not all(any(str(path).startswith(prefix + '/') for path in destinations)
                   for prefix in ('/inputs', '/checker')):
            raise ValueError('scientific input and checker mounts are required')
        if any(a == b or a in b.parents or b in a.parents
               for i, a in enumerate(destinations) for b in destinations[i + 1:]):
            raise ValueError('read-only mount destinations overlap')
        if (self.workspace == self.scratch or self.workspace in self.scratch.parents
                or self.scratch in self.workspace.parents):
            raise ValueError('writable mounts overlap')
        protected = (self.runtime, self.image, *(item.source for item in self.read_only_files))
        if any(root == item or root in item.parents
               for root in (self.workspace, self.scratch) for item in protected):
            raise ValueError('protected sources overlap writable mounts')

    def as_document(self) -> dict[str, object]:
        return {'schema_version': SCHEMA, 'run_id': self.run_id, 'runtime': str(self.runtime),
                'runtime_sha256': self.runtime_sha256, 'image': str(self.image),
                'image_sha256': self.image_sha256, 'workspace': str(self.workspace),
                'scratch': str(self.scratch), 'maximum_seconds': self.maximum_seconds,
                'maximum_output_bytes': self.maximum_output_bytes,
                'read_only_files': [{'source': str(item.source), 'sha256': item.sha256,
                                     'destination': item.destination} for item in self.read_only_files]}


def _trusted_file(path: Path, expected: str, *, retain: bool = False) -> bytes:
    """Require protected host sources, including every directory component."""
    _path(path)
    _digest(expected)
    for parent in reversed(path.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('command source ancestor is not trusted')
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 0 or before.st_mode & 0o022
                or (retain and before.st_size > 1048576)):
            raise ValueError('command source is not trusted')
        digest = hashlib.sha256()
        blocks: list[bytes] = []
        while block := os.read(descriptor, 1048576):
            digest.update(block)
            if retain:
                blocks.append(block)
        after = os.fstat(descriptor)
        identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        if identity(before) != identity(after) or digest.hexdigest() != expected:
            raise ValueError('trusted command source digest disagrees')
        return b''.join(blocks)
    finally:
        os.close(descriptor)


def load_command_environment(path: Path, expected_sha256: str) -> CommandEnvironment:
    """Load only administrator-owned configuration; never a model-authored profile."""
    payload = _trusted_file(path, expected_sha256, retain=True)
    value = json.loads(payload)
    fields = {'schema_version', 'run_id', 'runtime', 'runtime_sha256', 'image', 'image_sha256',
              'workspace', 'scratch', 'read_only_files', 'maximum_seconds', 'maximum_output_bytes'}
    if not isinstance(value, dict) or set(value) != fields or value['schema_version'] != SCHEMA:
        raise ValueError('command environment field set is invalid')
    if not isinstance(value['read_only_files'], list):
        raise ValueError('read-only files are invalid')
    files = []
    for item in value['read_only_files']:
        if not isinstance(item, dict) or set(item) != {'source', 'sha256', 'destination'}:
            raise ValueError('read-only file field set is invalid')
        files.append(ReadOnlyCommandFile(Path(item['source']), item['sha256'], item['destination']))
    result = CommandEnvironment(
        run_id=value['run_id'],
        runtime=Path(value['runtime']), runtime_sha256=value['runtime_sha256'],
        image=Path(value['image']), image_sha256=value['image_sha256'],
        workspace=Path(value['workspace']), scratch=Path(value['scratch']),
        read_only_files=tuple(files), maximum_seconds=value['maximum_seconds'],
        maximum_output_bytes=value['maximum_output_bytes'])
    canonical = (json.dumps(result.as_document(), sort_keys=True, separators=(',', ':')) + '\n').encode()
    if canonical != payload:
        raise ValueError('command environment is noncanonical')
    return result


def build_command_invocation(profile: CommandEnvironment, request: WorkflowCommandRequest
                             ) -> tuple[tuple[str, ...], dict[str, str]]:
    if request.timeout_seconds > profile.maximum_seconds:
        raise CommandTimeoutLimitError('command timeout exceeds execution environment limit')
    argv = [str(profile.runtime), 'exec', '--containall', '--cleanenv', '--no-eval',
            '--no-home', '--no-mount', 'home,cwd,hostfs,bind-paths',
            '--pwd', request.cwd,
            '--bind', f'{profile.workspace}:/work:rw',
            '--bind', f'{profile.scratch}:/scratch:rw']
    for item in profile.read_only_files:
        argv.extend(('--bind', f'{item.source}:{item.destination}:ro'))
    argv.extend((str(profile.image), *request.argv))
    # Do not inherit host runtime bind controls, LD_PRELOAD, credentials or model
    # API keys. This is the runtime frontend's environment, not a shell filter.
    env = {'PATH': '/usr/bin:/bin', 'HOME': '/nonexistent', 'LANG': 'C', 'LC_ALL': 'C'}
    return tuple(argv), env


@dataclass(frozen=True)
class CommandProcessResult:
    returncode: int | None
    stdout: bytes
    stderr: bytes
    termination_reason: str
    output_truncated: bool
    start_errno: int | None = None

    def as_document(self) -> dict[str, object]:
        return {'schema_version': 'ambit.workflow-command-result/v0.1',
                'returncode': self.returncode, 'stdout_base64': base64.b64encode(self.stdout).decode('ascii'),
                'stderr_base64': base64.b64encode(self.stderr).decode('ascii'),
                'termination_reason': self.termination_reason,
                'output_truncated': self.output_truncated, 'start_errno': self.start_errno,
                'evidence_kind': 'execution-adapter-result', 'native_coverage_established': False}


def run_bounded_process(argv: tuple[str, ...], *, environment: dict[str, str], stdin: bytes,
                        timeout_seconds: int, maximum_output_bytes: int) -> CommandProcessResult:
    """Drain both pipes with bounded memory; never retry execution after uncertainty.

    Internal process primitive, not a public host-execution alternative. The
    production adapter below must validate/build the isolated invocation first.
    """
    if os.name != 'posix' or timeout_seconds <= 0 or maximum_output_bytes <= 0:
        raise ValueError('unsupported process execution or limits')
    output = [bytearray(), bytearray()]
    reason, truncated = 'exited', False
    with tempfile.TemporaryFile() as input_file, selectors.DefaultSelector() as selector:
        input_file.write(stdin)
        input_file.seek(0)
        try:
            process = subprocess.Popen(argv, stdin=input_file, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, env=environment, cwd='/',
                                       start_new_session=True, close_fds=True)
        except OSError as exc:
            return CommandProcessResult(None, b'', b'', 'start-failed', False, exc.errno)
        assert process.stdout is not None and process.stderr is not None
        for index, stream in enumerate((process.stdout, process.stderr)):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, index)
        deadline = time.monotonic() + timeout_seconds
        cleanup_deadline: float | None = None

        def terminate() -> None:
            nonlocal cleanup_deadline
            if cleanup_deadline is None:
                cleanup_deadline = time.monotonic() + 5
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

        try:
            while selector.get_map() or process.poll() is None:
                now = time.monotonic()
                if cleanup_deadline is None and now >= deadline:
                    reason = 'timeout'
                    terminate()
                if cleanup_deadline is not None and now >= cleanup_deadline:
                    reason = 'cleanup-incomplete'
                    break
                for key, _ in selector.select(timeout=0.05):
                    try:
                        block = os.read(key.fileobj.fileno(), 8192)
                    except BlockingIOError:
                        continue
                    if not block:
                        selector.unregister(key.fileobj)
                        continue
                    remaining = maximum_output_bytes - sum(map(len, output))
                    output[key.data].extend(block[:remaining])
                    if len(block) > remaining:
                        truncated = True
                        if cleanup_deadline is None:
                            reason = 'output-limit'
                            terminate()
            returncode = process.poll()
            return CommandProcessResult(returncode, bytes(output[0]), bytes(output[1]), reason, truncated)
        finally:
            if process.poll() is None:
                terminate()
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
            process.stdout.close()
            process.stderr.close()


def validate_command_environment(profile: CommandEnvironment) -> None:
    """Validate protected inputs and the authoring roots before command dispatch."""
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise ValueError('workflow commands require an unprivileged Linux identity')
    for path, digest in ((profile.runtime, profile.runtime_sha256), (profile.image, profile.image_sha256),
                         *((item.source, item.sha256) for item in profile.read_only_files)):
        _trusted_file(path, digest)
    for root in (profile.workspace, profile.scratch):
        # Root-owned parents prevent the workload replacing the mount source.
        # The directory itself belongs to the workload and is intentionally writable.
        for parent in root.parents:
            info = parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
                raise ValueError('writable mount parent is not trusted')
        info = root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError('writable mount is not a private workflow directory')


def execute_workflow_command(profile: CommandEnvironment,
                             request: WorkflowCommandRequest) -> CommandProcessResult:
    """Execute as an unprivileged workflow identity; isolation failure has no fallback."""
    argv, environment = build_command_invocation(profile, request)
    validate_command_environment(profile)
    return run_bounded_process(argv, environment=environment, stdin=request.stdin,
                               timeout_seconds=request.timeout_seconds,
                               maximum_output_bytes=profile.maximum_output_bytes)
