"""Linux FAN_OPEN_EXEC_PERM producer for exact executable descriptors."""

from __future__ import annotations

import ctypes
import os
import select
import stat
import struct
import time
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Callable, Literal, Protocol

from .schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
    TrustedExecutableHandoffTerminal,
)
from .storage.json_trusted_executable_handoff import (
    encode_trusted_executable_handoff_record,
)
from .trusted_executable_identity_linux import (
    TrustedExecutableIdentityLinuxError,
    measure_trusted_executable_handle,
)


FANOTIFY_METADATA_VERSION = 3
FAN_CLOEXEC = 0x00000001
FAN_NONBLOCK = 0x00000002
FAN_CLASS_PRE_CONTENT = 0x00000008
FAN_MARK_ADD = 0x00000001
FAN_MARK_MOUNT = 0x00000010
FAN_MARK_FILESYSTEM = 0x00000100
FAN_OPEN_EXEC_PERM = 0x00040000
FAN_Q_OVERFLOW = 0x00004000
FAN_ALLOW = 0x01
FAN_DENY = 0x02
FAN_NOFD = -1
AT_FDCWD = -100
_METADATA = struct.Struct("=IBBHQii")
_RESPONSE = struct.Struct("=iI")
_READ_BYTES = 256 * 1024
_CGROUP_ROOT = Path("/sys/fs/cgroup")


class TrustedExecutableFanotifyLinuxError(RuntimeError):
    """Raised when exact live descriptor collection cannot remain complete."""


@dataclass(frozen=True)
class FanotifyEvent:
    """One validated kernel event with an owned executable descriptor."""

    descriptor: int
    caller_tgid: int
    mask: int
    overflow: bool = False


class FanotifyBackend(Protocol):
    mark_scope: str
    def poll(self, timeout_milliseconds: int) -> tuple[FanotifyEvent, ...]: ...
    def respond(self, descriptor: int, *, allow: bool) -> None: ...
    def close_event(self, descriptor: int) -> None: ...
    def close(self) -> None: ...


def decode_fanotify_events(payload: bytes) -> tuple[FanotifyEvent, ...]:
    """Decode one complete fanotify read without trusting native alignment."""

    if not isinstance(payload, bytes) or not payload:
        raise TrustedExecutableFanotifyLinuxError(
            "fanotify event buffer is invalid"
        )
    result: list[FanotifyEvent] = []
    offset = 0
    while offset < len(payload):
        if len(payload) - offset < _METADATA.size:
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify metadata is truncated"
            )
        event_len, version, reserved, metadata_len, mask, fd, pid = (
            _METADATA.unpack_from(payload, offset)
        )
        if (
            version != FANOTIFY_METADATA_VERSION
            or reserved != 0
            or metadata_len != _METADATA.size
            or event_len != metadata_len
            or event_len > len(payload) - offset
        ):
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify metadata is invalid"
            )
        overflow = bool(mask & FAN_Q_OVERFLOW)
        if overflow:
            if mask != FAN_Q_OVERFLOW or fd != FAN_NOFD or pid != 0:
                raise TrustedExecutableFanotifyLinuxError(
                    "fanotify overflow event is invalid"
                )
        elif fd < 0 or pid < 1:
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify event identity is invalid"
            )
        result.append(FanotifyEvent(fd, pid, mask, overflow))
        offset += event_len
    return tuple(result)


class LinuxFanotifyBackend:
    """Minimal strict wrapper around the Linux fanotify permission API."""

    def __init__(self, watched_mounts: tuple[str, ...], *,
                 mark_scope: Literal['mount', 'filesystem'] = 'mount') -> None:
        if (
            os.name != "posix"
            or not isinstance(watched_mounts, tuple)
            or not watched_mounts
            or any(not isinstance(item, str) for item in watched_mounts)
            or tuple(sorted(set(watched_mounts))) != watched_mounts
            or mark_scope not in ('mount', 'filesystem')
        ):
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify configuration is invalid"
            )
        # Filesystem marks follow the same filesystem through cloned/bind
        # mounts. Neither scope automatically registers a newly created
        # filesystem. Unsupported marks must fail; never downgrade silently.
        self.mark_scope = mark_scope
        mark_flag = FAN_MARK_MOUNT if mark_scope == 'mount' else FAN_MARK_FILESYSTEM
        library = ctypes.CDLL(None, use_errno=True)
        try:
            initialize = library.fanotify_init
            mark = library.fanotify_mark
        except AttributeError as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify API is unavailable"
            ) from exc
        initialize.argtypes = (ctypes.c_uint, ctypes.c_uint)
        initialize.restype = ctypes.c_int
        mark.argtypes = (
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint64,
            ctypes.c_int,
            ctypes.c_char_p,
        )
        mark.restype = ctypes.c_int
        event_flags = (
            os.O_RDONLY
            | getattr(os, "O_CLOEXEC", 0)
            | getattr(os, "O_LARGEFILE", 0)
        )
        descriptor = initialize(
            FAN_CLOEXEC | FAN_NONBLOCK | FAN_CLASS_PRE_CONTENT,
            event_flags,
        )
        if descriptor < 0:
            error = ctypes.get_errno()
            raise TrustedExecutableFanotifyLinuxError(
                f"fanotify initialization failed: errno={error}"
            )
        self._descriptor = descriptor
        self._closed = False
        try:
            for path in watched_mounts:
                encoded = os.fsencode(path)
                try:
                    metadata = os.lstat(path)
                except OSError as exc:
                    raise TrustedExecutableFanotifyLinuxError(
                        "fanotify watched mount is unavailable"
                    ) from exc
                if (
                    not encoded.startswith(b"/")
                    or b"\x00" in encoded
                    or stat.S_ISLNK(metadata.st_mode)
                    or not stat.S_ISDIR(metadata.st_mode)
                    or not os.path.ismount(path)
                    or mark(
                        descriptor,
                        FAN_MARK_ADD | mark_flag,
                        FAN_OPEN_EXEC_PERM,
                        AT_FDCWD,
                        encoded,
                    )
                    != 0
                ):
                    error = ctypes.get_errno()
                    raise TrustedExecutableFanotifyLinuxError(
                        f"fanotify {mark_scope} mark failed: errno={error}"
                    )
        except Exception:
            os.close(descriptor)
            self._closed = True
            raise
        self._poller = select.poll()
        self._poller.register(descriptor, select.POLLIN | select.POLLERR)

    def poll(self, timeout_milliseconds: int) -> tuple[FanotifyEvent, ...]:
        if self._closed:
            raise TrustedExecutableFanotifyLinuxError("fanotify is closed")
        ready = self._poller.poll(timeout_milliseconds)
        if not ready:
            return ()
        if any(flags & (select.POLLERR | select.POLLNVAL) for _, flags in ready):
            raise TrustedExecutableFanotifyLinuxError("fanotify poll failed")
        try:
            payload = os.read(self._descriptor, _READ_BYTES)
        except BlockingIOError:
            return ()
        except OSError as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify read failed"
            ) from exc
        return decode_fanotify_events(payload)

    def respond(self, descriptor: int, *, allow: bool) -> None:
        try:
            payload = _RESPONSE.pack(descriptor, FAN_ALLOW if allow else FAN_DENY)
            written = os.write(self._descriptor, payload)
        except (OSError, struct.error) as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify permission response failed"
            ) from exc
        if written != len(payload):
            raise TrustedExecutableFanotifyLinuxError(
                "fanotify permission response was incomplete"
            )

    def close_event(self, descriptor: int) -> None:
        if descriptor >= 0:
            os.close(descriptor)

    def close(self) -> None:
        if not self._closed:
            self._poller.unregister(self._descriptor)
            os.close(self._descriptor)
            self._closed = True


def _read_proc(path: Path, maximum: int = 1024 * 1024) -> bytes:
    try:
        before = path.lstat()
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or before.st_size > maximum
        ):
            raise OSError("unsafe")
        descriptor = os.open(
            path,
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_CLOEXEC", 0),
        )
        try:
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = os.read(descriptor, min(65536, maximum + 1 - total))
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
                if total > maximum:
                    raise OSError("oversized")
            payload = b"".join(chunks)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            f"trusted procfs source is unavailable: {path.name}"
        ) from exc
    identity = lambda value: (
        value.st_dev,
        value.st_ino,
        value.st_mode,
        value.st_uid,
        value.st_size,
        value.st_mtime_ns,
        value.st_ctime_ns,
    )
    if identity(before) != identity(after) or not payload:
        raise TrustedExecutableFanotifyLinuxError(
            f"trusted procfs source changed: {path.name}"
        )
    return payload


def _caller_start_ticks(pid: int) -> int:
    payload = _read_proc(Path(f"/proc/{pid}/stat"))
    close = payload.rfind(b")")
    if close < 2 or close + 2 >= len(payload):
        raise TrustedExecutableFanotifyLinuxError("process stat is invalid")
    fields = payload[close + 2 :].split()
    try:
        value = int(fields[19])
    except (IndexError, ValueError) as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "process start identity is invalid"
        ) from exc
    if value < 1:
        raise TrustedExecutableFanotifyLinuxError(
            "process start identity is invalid"
        )
    return value


def _cgroup_filesystem_path(relative: str) -> str:
    if (
        not isinstance(relative, str)
        or not relative.startswith("/")
        or relative == "/"
        or relative.endswith("/")
        or "//" in relative
        or any(part in {"", ".", ".."} for part in relative.split("/")[1:])
    ):
        raise TrustedExecutableFanotifyLinuxError("process cgroup is invalid")
    return str(_CGROUP_ROOT.joinpath(*relative.split("/")[1:]))


def _caller_cgroup(pid: int) -> str:
    payload = _read_proc(Path(f"/proc/{pid}/cgroup"))
    lines = payload.splitlines()
    if len(lines) != 1 or not lines[0].startswith(b"0::/"):
        raise TrustedExecutableFanotifyLinuxError("process cgroup is invalid")
    try:
        value = lines[0][3:].decode("utf-8")
    except UnicodeDecodeError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "process cgroup is invalid"
        ) from exc
    return _cgroup_filesystem_path(value)


def _scope_matches(context: TrustedExecutableHandoffContext, value: str) -> bool:
    return value == context.target_cgroup_path or (
        context.scope_match == "target_and_descendants"
        and value.startswith(context.target_cgroup_path + "/")
    )


def _cgroup_id(value: str) -> int:
    path = Path(value)
    try:
        relative = path.relative_to(_CGROUP_ROOT)
        metadata = path.lstat()
    except OSError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "process cgroup identity is unavailable"
        ) from exc
    except ValueError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "process cgroup identity is invalid"
        ) from exc
    if (
        not relative.parts
        or ".." in relative.parts
        or stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_ino < 1
    ):
        raise TrustedExecutableFanotifyLinuxError(
            "process cgroup identity is invalid"
        )
    return metadata.st_ino


def _mount_namespace_inode(pid: int) -> int:
    try:
        metadata = Path(f"/proc/{pid}/ns/mnt").stat()
    except OSError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "process mount namespace is unavailable"
        ) from exc
    if metadata.st_ino < 1:
        raise TrustedExecutableFanotifyLinuxError(
            "process mount namespace is invalid"
        )
    return metadata.st_ino


def _mount_id(descriptor: int) -> int:
    payload = _read_proc(Path(f"/proc/self/fdinfo/{descriptor}"))
    matches = [line for line in payload.splitlines() if line.startswith(b"mnt_id:\t")]
    if len(matches) != 1:
        raise TrustedExecutableFanotifyLinuxError("mount ID is unavailable")
    try:
        value = int(matches[0].split(b"\t", 1)[1])
    except ValueError as exc:
        raise TrustedExecutableFanotifyLinuxError("mount ID is invalid") from exc
    if value < 1:
        raise TrustedExecutableFanotifyLinuxError("mount ID is invalid")
    return value


def _descriptor_path(descriptor: int) -> bytes:
    try:
        value = os.readlink(os.fsencode(f"/proc/self/fd/{descriptor}"))
    except OSError as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "descriptor path is unavailable"
        ) from exc
    result = value if isinstance(value, bytes) else os.fsencode(value)
    if not result or b"\x00" in result:
        raise TrustedExecutableFanotifyLinuxError(
            "descriptor path is invalid"
        )
    return result


def _boot_time_ns() -> int:
    clock = getattr(time, "CLOCK_BOOTTIME", None)
    if clock is None:
        raise TrustedExecutableFanotifyLinuxError(
            "boot clock is unavailable"
        )
    try:
        value = time.clock_gettime_ns(clock)
    except (OSError, ValueError) as exc:
        raise TrustedExecutableFanotifyLinuxError(
            "boot clock is unavailable"
        ) from exc
    if value < 0:
        raise TrustedExecutableFanotifyLinuxError("boot clock is invalid")
    return value


class _Writer:
    def __init__(self, partial: Path, final: Path) -> None:
        if partial.parent != final.parent or partial == final:
            raise TrustedExecutableFanotifyLinuxError(
                "handoff output layout is invalid"
            )
        self._partial = partial
        self._final = final
        try:
            descriptor = os.open(
                partial,
                os.O_WRONLY
                | os.O_CREAT
                | os.O_EXCL
                | getattr(os, "O_NOFOLLOW", 0)
                | getattr(os, "O_CLOEXEC", 0),
                0o600,
            )
        except OSError as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "handoff output cannot be created"
            ) from exc
        self._stream = os.fdopen(descriptor, "wb", buffering=0)
        self._closed = False

    def append(self, record: object, *, durable: bool) -> None:
        try:
            self._stream.write(encode_trusted_executable_handoff_record(record))
            if durable:
                os.fsync(self._stream.fileno())
        except (OSError, ValueError) as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "handoff output write failed"
            ) from exc

    def publish(self) -> None:
        try:
            os.fsync(self._stream.fileno())
            self._stream.close()
            self._closed = True
            if self._final.exists() or self._final.is_symlink():
                raise FileExistsError(self._final)
            os.rename(self._partial, self._final)
            directory = os.open(
                self._final.parent,
                os.O_RDONLY | getattr(os, "O_DIRECTORY", 0),
            )
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError as exc:
            raise TrustedExecutableFanotifyLinuxError(
                "handoff output publication failed"
            ) from exc

    def close(self) -> None:
        if not self._closed:
            self._stream.close()
            self._closed = True


@dataclass
class _Counters:
    events_received: int = 0
    permission_events: int = 0
    queue_overflows: int = 0
    unexpected_events: int = 0
    scope_matched: int = 0
    scope_unmatched: int = 0
    scope_failures: int = 0
    digests_succeeded: int = 0
    observations_written: int = 0
    observation_failures: int = 0
    allow_responses: int = 0
    deny_responses: int = 0
    response_failures: int = 0
    runtime_failures: int = 0

    def terminal(
        self,
        producer_instance_id: str,
        *,
        error_code: str | None,
        schema_version: str,
    ) -> TrustedExecutableHandoffTerminal:
        return TrustedExecutableHandoffTerminal(
            schema_version=schema_version,
            producer_instance_id=producer_instance_id,
            status=(
                TrustedExecutableHandoffStatus.STOPPED
                if error_code is None
                else TrustedExecutableHandoffStatus.FAILED
            ),
            error_code=error_code,
            **{field.name: getattr(self, field.name) for field in fields(self)},
        )


def _observation(
    context: TrustedExecutableHandoffContext,
    event: FanotifyEvent,
    sequence: int,
    cgroup_path: str,
) -> TrustedExecutableHandleObservation:
    measurement = measure_trusted_executable_handle(event.descriptor)
    return TrustedExecutableHandleObservation(
        schema_version=context.schema_version,
        producer_instance_id=context.producer_instance_id,
        event_sequence=sequence,
        observed_boot_ns=_boot_time_ns(),
        caller_tgid=event.caller_tgid,
        caller_start_ticks=_caller_start_ticks(event.caller_tgid),
        caller_cgroup_path=cgroup_path,
        caller_cgroup_id=_cgroup_id(cgroup_path),
        mount_namespace_inode=_mount_namespace_inode(event.caller_tgid),
        mount_id=_mount_id(event.descriptor),
        device_major=measurement.device_major,
        device_minor=measurement.device_minor,
        inode=measurement.inode,
        inode_generation=0,
        file_size=measurement.file_size,
        ctime_ns=measurement.ctime_ns,
        observed_descriptor_path=_descriptor_path(event.descriptor),
        executable_sha256=measurement.executable_sha256,
        response="allow-requested-after-durable-observation",
    )


def collect_trusted_executable_handoff(
    *,
    context: TrustedExecutableHandoffContext,
    partial_output: Path,
    final_output: Path,
    backend: FanotifyBackend,
    stop_requested: Callable[[], bool],
    on_ready: Callable[[], None] | None = None,
    poll_milliseconds: int = 25,
) -> TrustedExecutableHandoffTerminal:
    """Collect until stopped, denying target exec when observation fails."""

    if (not isinstance(context, TrustedExecutableHandoffContext)
            or getattr(backend, 'mark_scope', None) != context.mark_scope):
        backend.close()
        raise TrustedExecutableFanotifyLinuxError(
            'handoff context disagrees with backend watch scope'
        )
    if (
        not isinstance(context, TrustedExecutableHandoffContext)
        or not isinstance(partial_output, Path)
        or not partial_output.is_absolute()
        or not isinstance(final_output, Path)
        or not final_output.is_absolute()
        or not callable(stop_requested)
        or (on_ready is not None and not callable(on_ready))
        or isinstance(poll_milliseconds, bool)
        or not isinstance(poll_milliseconds, int)
        or not 1 <= poll_milliseconds <= 1000
    ):
        raise TrustedExecutableFanotifyLinuxError(
            "handoff collection request is invalid"
        )
    try:
        writer = _Writer(partial_output, final_output)
    except Exception:
        backend.close()
        raise
    counters = _Counters()
    error_code: str | None = None
    sequence = 0
    try:
        writer.append(context, durable=True)
        if on_ready is not None:
            on_ready()
        while not stop_requested():
            try:
                events = backend.poll(poll_milliseconds)
            except Exception:
                counters.runtime_failures += 1
                error_code = "fanotify-runtime-failed"
                break
            for event in events:
                counters.events_received += 1
                sequence += 1
                if event.overflow:
                    counters.queue_overflows += 1
                    error_code = error_code or "fanotify-queue-overflow"
                    continue
                allow = False
                try:
                    if event.mask != FAN_OPEN_EXEC_PERM:
                        counters.unexpected_events += 1
                        error_code = error_code or "fanotify-event-unexpected"
                    else:
                        counters.permission_events += 1
                        try:
                            cgroup_path = _caller_cgroup(event.caller_tgid)
                            matched = _scope_matches(context, cgroup_path)
                        except TrustedExecutableFanotifyLinuxError:
                            counters.scope_failures += 1
                            error_code = error_code or "fanotify-scope-failed"
                        else:
                            if not matched:
                                counters.scope_unmatched += 1
                                allow = True
                            else:
                                counters.scope_matched += 1
                                try:
                                    observation = _observation(
                                        context, event, sequence, cgroup_path
                                    )
                                    counters.digests_succeeded += 1
                                    writer.append(observation, durable=True)
                                    counters.observations_written += 1
                                    allow = True
                                except (
                                    OSError,
                                    ValueError,
                                    TrustedExecutableIdentityLinuxError,
                                    TrustedExecutableFanotifyLinuxError,
                                ):
                                    counters.observation_failures += 1
                                    error_code = (
                                        error_code
                                        or "fanotify-observation-failed"
                                    )
                    try:
                        backend.respond(event.descriptor, allow=allow)
                        if allow:
                            counters.allow_responses += 1
                        else:
                            counters.deny_responses += 1
                    except Exception:
                        counters.response_failures += 1
                        error_code = error_code or "fanotify-response-failed"
                finally:
                    try:
                        backend.close_event(event.descriptor)
                    except OSError:
                        counters.runtime_failures += 1
                        error_code = error_code or "fanotify-close-failed"
        terminal = counters.terminal(
            context.producer_instance_id,
            error_code=error_code,
            schema_version=context.schema_version,
        )
        writer.append(terminal, durable=True)
        writer.publish()
        return terminal
    finally:
        writer.close()
        backend.close()
