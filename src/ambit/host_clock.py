"""Explicit host/boot/primitive identities; no implicit clock conversion."""

from __future__ import annotations

import enum
import time
import uuid
from dataclasses import dataclass


class HostClockSource(str, enum.Enum):
    BOOTTIME = "CLOCK_BOOTTIME"
    MONOTONIC = "CLOCK_MONOTONIC"


@dataclass(frozen=True)
class HostClockDomain:
    source_host: str
    boot_id: str
    source: HostClockSource

    def __post_init__(self) -> None:
        if (not isinstance(self.source_host, str) or not self.source_host
                or self.source_host != self.source_host.strip() or "\0" in self.source_host
                or not isinstance(self.boot_id, str) or str(uuid.UUID(self.boot_id)) != self.boot_id
                or not isinstance(self.source, HostClockSource)):
            raise ValueError("host clock identity is invalid")

    @property
    def domain_id(self) -> str:
        primitive = "boottime" if self.source is HostClockSource.BOOTTIME else "monotonic"
        return f"linux-{primitive}:{self.boot_id}"

    @classmethod
    def from_domain_id(cls, source_host: str, domain_id: str, source: str) -> HostClockDomain:
        if not isinstance(domain_id, str) or ":" not in domain_id:
            raise ValueError("host clock domain is invalid")
        try:
            value = cls(source_host, domain_id.split(":", 1)[1], HostClockSource(source))
        except (TypeError, ValueError) as exc:
            raise ValueError("host clock domain is invalid") from exc
        if domain_id != value.domain_id:
            raise ValueError("host clock domain and primitive disagree")
        return value


def read_host_clock_ns(source: HostClockSource) -> int:
    """Read only the declared kernel clock; unsupported sources fail closed."""
    if not isinstance(source, HostClockSource):
        raise ValueError("host clock primitive is invalid")
    clock = getattr(time, source.value, None)
    if clock is None:
        raise ValueError(f"host clock primitive is unavailable: {source.value}")
    value = time.clock_gettime_ns(clock)
    if type(value) is not int or value < 0:
        raise ValueError("host clock sample is invalid")
    return value
