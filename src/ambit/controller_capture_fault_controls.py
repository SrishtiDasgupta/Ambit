"""Lifetime-bound Linux signals for explicitly selected engineering fault cells."""

from __future__ import annotations

import os
import select
import signal
import time
from dataclasses import dataclass

from .controller_capture import ControllerProcessObservation, _subject
from .controller_capture_linux import observe_controller_process
from .host_clock import HostClockSource, read_host_clock_ns


def clock() -> int:
    return read_host_clock_ns(HostClockSource.BOOTTIME)


def stat_fields(value: ControllerProcessObservation) -> list[bytes]:
    return value.proc_stat.rsplit(b")", 1)[1].split()


def validate_collector(value: ControllerProcessObservation, *, collector_pid: int, collector_sha256: str,
                       receiver_pid: int, boot_id: str, source_host: str) -> None:
    """A trusted context PID alone cannot authorize signalling another process."""
    if (value.pid != collector_pid or value.uid != 0 or value.executable_sha256 != collector_sha256
            or value.boot_id != boot_id or value.source_host != source_host
            or int(stat_fields(value)[1]) != receiver_pid):
        raise ValueError("fault collector lifetime, parent or executable disagrees")


def verify_pause_evidence(value: dict[str, object], **expected: object) -> None:
    fields = {"schema_version", "collector", "stopped_collector", "resumed_collector", "receiver_pid",
              "stopped_boottime_ns", "release_boottime_ns", "work_done_boottime_ns", "resume_requested_boottime_ns", "pidfd_signalling"}
    if set(value) != fields or value["schema_version"] != "ambit.controller-collector-pause/v0.1" or value["pidfd_signalling"] is not True:
        raise ValueError("collector pause evidence is invalid")
    subjects = [_subject(value[key]) for key in ("collector", "stopped_collector", "resumed_collector")]
    for subject in subjects:
        validate_collector(subject, receiver_pid=value["receiver_pid"], **expected)
    if any(item.identity_key != subjects[0].identity_key for item in subjects) or stat_fields(subjects[1])[0] not in {b"T", b"t"}:
        raise ValueError("collector stopped/resumed lifetime disagrees")
    times = [value[key] for key in ("stopped_boottime_ns", "release_boottime_ns", "work_done_boottime_ns", "resume_requested_boottime_ns")]
    if any(type(item) is not int or item < 0 for item in times) or times != sorted(times):
        raise ValueError("fault stress interval is outside the collector pause")


@dataclass
class PinnedProcess:
    descriptor: int
    subject: ControllerProcessObservation

    @classmethod
    def open(cls, pid: int) -> PinnedProcess:
        before = observe_controller_process(pid=pid)
        descriptor = os.pidfd_open(pid, 0)
        try:
            after = observe_controller_process(pid=pid)
            if before.identity_key != after.identity_key or select.select([descriptor], [], [], 0)[0]:
                raise ValueError("fault target changed while opening pidfd")
            return cls(descriptor, after)
        except BaseException:
            os.close(descriptor)
            raise

    def send(self, number: int) -> None:
        if select.select([self.descriptor], [], [], 0)[0]:
            raise ValueError("fault target exited before signalling")
        signal.pidfd_send_signal(self.descriptor, number)

    def stopped(self) -> ControllerProcessObservation:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            value = observe_controller_process(pid=self.subject.pid)
            if value.identity_key != self.subject.identity_key:
                raise ValueError("fault target lifetime changed")
            if stat_fields(value)[0] in {b"T", b"t"}:
                return value
            time.sleep(0.02)
        raise TimeoutError("collector did not enter a stopped state")

    def exited(self) -> bool:
        return bool(select.select([self.descriptor], [], [], 0)[0])

    def close(self) -> None:
        os.close(self.descriptor)
