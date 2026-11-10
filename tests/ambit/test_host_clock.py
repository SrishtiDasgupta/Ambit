from __future__ import annotations

import pytest

from src.ambit import host_clock as module
from src.ambit.host_clock import HostClockDomain, HostClockSource, read_host_clock_ns


BOOT = "12345678-1234-1234-1234-123456789abc"


def test_clock_identity_requires_host_boot_and_primitive_not_a_shared_boot_label() -> None:
    clock = HostClockDomain("host-a", BOOT, HostClockSource.BOOTTIME)
    assert clock.domain_id == "linux-boottime:" + BOOT
    assert clock != HostClockDomain("host-b", BOOT, HostClockSource.BOOTTIME)
    assert clock != HostClockDomain("host-a", "22345678-1234-1234-1234-123456789abc", HostClockSource.BOOTTIME)
    assert clock != HostClockDomain("host-a", BOOT, HostClockSource.MONOTONIC)
    assert HostClockDomain.from_domain_id("host-a", clock.domain_id, "CLOCK_BOOTTIME") == clock
    for label in ("boot:" + BOOT, "linux-boot:" + BOOT, "linux-monotonic:" + BOOT):
        with pytest.raises(ValueError, match="clock domain"):
            HostClockDomain.from_domain_id("host-a", label, "CLOCK_BOOTTIME")


def test_boottime_reader_uses_the_declared_clock_primitive(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []
    monkeypatch.setattr(module.time, "CLOCK_BOOTTIME", 901, raising=False)
    monkeypatch.setattr(module.time, "CLOCK_MONOTONIC", 902)
    monkeypatch.setattr(module.time, "clock_gettime_ns", lambda clock: calls.append(clock) or 12345)
    assert read_host_clock_ns(HostClockSource.BOOTTIME) == 12345
    assert calls == [901]


def test_missing_boottime_support_never_falls_back_to_monotonic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(module.time, "CLOCK_BOOTTIME", raising=False)
    monkeypatch.setattr(module.time, "monotonic_ns", lambda: pytest.fail("clock fallback is forbidden"))
    with pytest.raises(ValueError, match="unavailable"):
        read_host_clock_ns(HostClockSource.BOOTTIME)


@pytest.mark.parametrize("source_host,boot_id", [(" ", BOOT), ("host-a", "not-a-boot")])
def test_clock_identity_rejects_incomplete_host_provenance(source_host: str, boot_id: str) -> None:
    with pytest.raises(ValueError):
        HostClockDomain(source_host, boot_id, HostClockSource.BOOTTIME)
