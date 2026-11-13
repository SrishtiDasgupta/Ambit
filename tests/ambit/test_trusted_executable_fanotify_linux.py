from __future__ import annotations

import os
import struct
import ctypes
import errno
from pathlib import Path

import pytest

from src.ambit.schemas.trusted_executable_handoff import (
    TrustedExecutableHandleObservation,
    TrustedExecutableHandoffContext,
    TrustedExecutableHandoffStatus,
)
from src.ambit.storage.json_trusted_executable_handoff import (
    decode_trusted_executable_handoff_stream,
)
from src.ambit.trusted_executable_fanotify_linux import (
    FANOTIFY_METADATA_VERSION,
    FAN_NOFD,
    FAN_OPEN_EXEC_PERM,
    FAN_Q_OVERFLOW,
    FanotifyEvent,
    TrustedExecutableFanotifyLinuxError,
    _cgroup_filesystem_path,
    collect_trusted_executable_handoff,
    decode_fanotify_events,
)


BOOT_ID = "22222222-2222-4222-8222-222222222222"
_METADATA = struct.Struct("=IBBHQii")


@pytest.mark.parametrize('scope,flag', [('mount', 0x10), ('filesystem', 0x100)])
@pytest.mark.parametrize('mark_fails', [False, True])
def test_backend_selects_exact_mark_scope_and_never_falls_back(tmp_path, monkeypatch, scope, flag, mark_fails):
    from src.ambit import trusted_executable_fanotify_linux as module

    class Function:
        def __init__(self, function):
            self.function = function

        def __call__(self, *args):
            return self.function(*args)

    reader, writer = os.pipe()
    descriptors, marks = [], []

    def initialize(*_args):
        descriptor = os.dup(reader)
        descriptors.append(descriptor)
        return descriptor

    def mark(*args):
        marks.append(args)
        if mark_fails:
            ctypes.set_errno(errno.EOPNOTSUPP)
            return -1
        return 0

    class Library:
        fanotify_init = Function(initialize)
        fanotify_mark = Function(mark)

    # Only the kernel/libc mount interface is substituted. Actual descriptors,
    # directory metadata, argument validation and cleanup execute unchanged.
    monkeypatch.setattr(module.ctypes, 'CDLL', lambda *args, **kwargs: Library())
    monkeypatch.setattr(module.os.path, 'ismount', lambda path: path == str(tmp_path))
    try:
        if mark_fails:
            with pytest.raises(TrustedExecutableFanotifyLinuxError, match='mark failed'):
                module.LinuxFanotifyBackend((str(tmp_path),), mark_scope=scope)
        else:
            backend = module.LinuxFanotifyBackend((str(tmp_path),), mark_scope=scope)
            assert backend.mark_scope == scope
            backend.close()
        assert len(marks) == 1
        assert marks[0][1:3] == (module.FAN_MARK_ADD | flag, FAN_OPEN_EXEC_PERM)
        with pytest.raises(OSError):
            os.fstat(descriptors[0])
    finally:
        os.close(reader)
        os.close(writer)


def test_unknown_watch_scope_is_rejected_before_kernel_initialization():
    from src.ambit.trusted_executable_fanotify_linux import LinuxFanotifyBackend
    with pytest.raises(TrustedExecutableFanotifyLinuxError, match='configuration'):
        LinuxFanotifyBackend(('/',), mark_scope='automatic')


class _Backend:
    def __init__(self, events: tuple[FanotifyEvent, ...]) -> None:
        self.mark_scope = 'mount'
        self.events = events
        self.poll_count = 0
        self.responses: list[tuple[int, bool]] = []
        self.closed_events: list[int] = []
        self.closed = False

    def poll(self, _: int) -> tuple[FanotifyEvent, ...]:
        self.poll_count += 1
        return self.events if self.poll_count == 1 else ()

    def respond(self, descriptor: int, *, allow: bool) -> None:
        self.responses.append((descriptor, allow))

    def close_event(self, descriptor: int) -> None:
        self.closed_events.append(descriptor)
        os.close(descriptor)

    def close(self) -> None:
        self.closed = True


class _FailingResponseBackend(_Backend):
    def respond(self, descriptor: int, *, allow: bool) -> None:
        raise TrustedExecutableFanotifyLinuxError("injected response failure")


def _context() -> TrustedExecutableHandoffContext:
    return TrustedExecutableHandoffContext(
        run_id="run-001",
        source_host="white-lion-node3",
        boot_id=BOOT_ID,
        producer_instance_id="exec-handoff:node3:1",
        target_cgroup_path="/job_42",
        scope_match="target_and_descendants",
        watched_mounts=("/",),
        trust_domain="trusted-host-executable-registry",
    )


def test_decodes_permission_and_overflow_events_exactly() -> None:
    permission = _METADATA.pack(
        _METADATA.size,
        FANOTIFY_METADATA_VERSION,
        0,
        _METADATA.size,
        FAN_OPEN_EXEC_PERM,
        9,
        400,
    )
    overflow = _METADATA.pack(
        _METADATA.size,
        FANOTIFY_METADATA_VERSION,
        0,
        _METADATA.size,
        FAN_Q_OVERFLOW,
        FAN_NOFD,
        0,
    )

    assert decode_fanotify_events(permission + overflow) == (
        FanotifyEvent(9, 400, FAN_OPEN_EXEC_PERM, False),
        FanotifyEvent(FAN_NOFD, 0, FAN_Q_OVERFLOW, True),
    )

    with pytest.raises(TrustedExecutableFanotifyLinuxError, match="truncated"):
        decode_fanotify_events(permission[:-1])

    invalid_overflow = _METADATA.pack(
        _METADATA.size,
        FANOTIFY_METADATA_VERSION,
        0,
        _METADATA.size,
        FAN_Q_OVERFLOW | FAN_OPEN_EXEC_PERM,
        FAN_NOFD,
        0,
    )
    with pytest.raises(TrustedExecutableFanotifyLinuxError, match="overflow"):
        decode_fanotify_events(invalid_overflow)


def test_cgroup_membership_is_normalized_to_the_cgroup_filesystem() -> None:
    assert _cgroup_filesystem_path(
        "/system.slice/ambit-job.service"
    ) == "/sys/fs/cgroup/system.slice/ambit-job.service"

    for invalid in ("/", "relative", "/system.slice/../escape", "/double//slash"):
        with pytest.raises(
            TrustedExecutableFanotifyLinuxError,
            match="process cgroup is invalid",
        ):
            _cgroup_filesystem_path(invalid)


@pytest.mark.parametrize('context_scope,backend_scope', [('mount', 'filesystem'), ('filesystem', 'mount')])
def test_backend_scope_disagreement_cannot_publish_or_announce_ready(tmp_path, context_scope, backend_scope):
    from dataclasses import replace
    from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
    backend = _Backend(())
    backend.mark_scope = backend_scope
    context = replace(_context(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02, mark_scope=context_scope)
    ready = []
    with pytest.raises(TrustedExecutableFanotifyLinuxError, match='handoff context.*watch scope'):
        collect_trusted_executable_handoff(context=context, partial_output=tmp_path / 'partial',
            final_output=tmp_path / 'final', backend=backend, stop_requested=lambda: True,
            on_ready=lambda: ready.append(True))
    assert backend.closed
    assert not ready
    assert not (tmp_path / 'partial').exists()
    assert not (tmp_path / 'final').exists()


def test_undeclared_backend_scope_is_not_assumed_to_be_mount(tmp_path):
    backend = _Backend(())
    del backend.mark_scope
    with pytest.raises(TrustedExecutableFanotifyLinuxError, match='watch scope'):
        collect_trusted_executable_handoff(context=_context(), partial_output=tmp_path / 'partial',
            final_output=tmp_path / 'final', backend=backend, stop_requested=lambda: True)
    assert backend.closed
    assert not (tmp_path / 'partial').exists()


@pytest.mark.parametrize('mark_scope', ['mount', 'filesystem'])
def test_durably_observes_target_descriptor_before_allowing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mark_scope: str,
) -> None:
    from dataclasses import replace
    from src.ambit.schemas.trusted_executable_handoff import TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02
    executable = tmp_path / "worker"
    executable.write_bytes(b"exact executable content")
    outside = os.open(executable, os.O_RDONLY)
    target = os.open(executable, os.O_RDONLY)
    backend = _Backend(
        (
            FanotifyEvent(outside, 300, FAN_OPEN_EXEC_PERM),
            FanotifyEvent(target, 400, FAN_OPEN_EXEC_PERM),
        )
    )
    backend.mark_scope = mark_scope
    context = replace(_context(), schema_version=TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02, mark_scope=mark_scope)
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._caller_cgroup",
        lambda pid: "/outside" if pid == 300 else "/job_42/step_0/task_0",
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._caller_start_ticks",
        lambda _: 200,
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._cgroup_id",
        lambda _: 99,
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._mount_namespace_inode",
        lambda _: 101,
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._mount_id",
        lambda _: 12,
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._descriptor_path",
        lambda _: b"/opt/workload/worker",
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._boot_time_ns",
        lambda: 10,
    )
    ready: list[bool] = []

    terminal = collect_trusted_executable_handoff(
        context=context,
        partial_output=tmp_path / "handoff.jsonl.partial",
        final_output=tmp_path / "handoff.jsonl",
        backend=backend,
        stop_requested=lambda: backend.poll_count >= 1,
        on_ready=lambda: ready.append(True),
    )

    records = decode_trusted_executable_handoff_stream(
        (tmp_path / "handoff.jsonl").read_bytes()
    )
    assert ready == [True]
    assert terminal.status is TrustedExecutableHandoffStatus.STOPPED
    assert terminal.scope_matched == 1
    assert terminal.scope_unmatched == 1
    assert terminal.observations_written == 1
    assert backend.responses == [(outside, True), (target, True)]
    assert backend.closed_events == [outside, target]
    assert backend.closed is True
    assert isinstance(records[1], TrustedExecutableHandleObservation)
    assert records[1].caller_tgid == 400
    assert records[0].mark_scope == mark_scope
    assert all(record.schema_version == TRUSTED_EXECUTABLE_HANDOFF_SCHEMA_V02 for record in records)


def test_denies_target_when_exact_descriptor_cannot_be_observed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    descriptor = os.open(tmp_path, os.O_RDONLY)
    backend = _Backend((FanotifyEvent(descriptor, 400, FAN_OPEN_EXEC_PERM),))
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._caller_cgroup",
        lambda _: "/job_42/step_0/task_0",
    )

    terminal = collect_trusted_executable_handoff(
        context=_context(),
        partial_output=tmp_path / "handoff.jsonl.partial",
        final_output=tmp_path / "handoff.jsonl",
        backend=backend,
        stop_requested=lambda: backend.poll_count >= 1,
    )

    assert terminal.status is TrustedExecutableHandoffStatus.FAILED
    assert terminal.observation_failures == 1
    assert terminal.deny_responses == 1
    assert backend.responses == [(descriptor, False)]


def test_queue_overflow_is_retained_as_terminal_loss(tmp_path: Path) -> None:
    backend = _Backend((FanotifyEvent(FAN_NOFD, 0, FAN_Q_OVERFLOW, True),))

    terminal = collect_trusted_executable_handoff(
        context=_context(),
        partial_output=tmp_path / "handoff.jsonl.partial",
        final_output=tmp_path / "handoff.jsonl",
        backend=backend,
        stop_requested=lambda: backend.poll_count >= 1,
    )

    assert terminal.status is TrustedExecutableHandoffStatus.FAILED
    assert terminal.events_received == 1
    assert terminal.queue_overflows == 1
    assert terminal.permission_events == 0
    assert terminal.error_code == "fanotify-queue-overflow"
    assert backend.responses == []
    assert backend.closed_events == []


def test_output_creation_failure_closes_backend(tmp_path: Path) -> None:
    partial = tmp_path / "handoff.jsonl.partial"
    partial.write_bytes(b"existing")
    backend = _Backend(())

    with pytest.raises(
        TrustedExecutableFanotifyLinuxError,
        match="cannot be created",
    ):
        collect_trusted_executable_handoff(
            context=_context(),
            partial_output=partial,
            final_output=tmp_path / "handoff.jsonl",
            backend=backend,
            stop_requested=lambda: True,
        )

    assert backend.closed is True


def test_response_failure_is_retained_and_stream_is_failed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executable = tmp_path / "worker"
    executable.write_bytes(b"outside-scope executable")
    descriptor = os.open(executable, os.O_RDONLY)
    backend = _FailingResponseBackend(
        (FanotifyEvent(descriptor, 300, FAN_OPEN_EXEC_PERM),)
    )
    monkeypatch.setattr(
        "src.ambit.trusted_executable_fanotify_linux._caller_cgroup",
        lambda _: "/outside",
    )

    terminal = collect_trusted_executable_handoff(
        context=_context(),
        partial_output=tmp_path / "handoff.jsonl.partial",
        final_output=tmp_path / "handoff.jsonl",
        backend=backend,
        stop_requested=lambda: backend.poll_count >= 1,
    )

    assert terminal.status is TrustedExecutableHandoffStatus.FAILED
    assert terminal.response_failures == 1
    assert terminal.error_code == "fanotify-response-failed"
    assert backend.closed_events == [descriptor]
