from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/network/network_qualification_connect_workload_v02.c"


def test_v02_workload_freezes_deterministic_connect_profiles() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    for profile in (
        "connect-ipv4-tcp-success",
        "connect-ipv4-tcp-refused",
        "connect-ipv4-tcp-unreachable",
        "permission-denied",
        "connect-ipv6-tcp-success",
        "connect-ipv6-tcp-refused",
        "connect-unix-pathname-stream-success",
        "connect-unix-abstract-stream-success",
    ):
        assert profile in source
    assert "SO_COOKIE" in source
    assert 'stat("/proc/self/ns/net"' in source
    assert "O_CREAT | O_EXCL" in source
    assert "ambit.network-sensor-qualification-workload/v0.1" in source
    assert "RELEASE_FD" in source
    assert "getaddrinfo" not in source
    assert "SO_BINDTODEVICE" in source
    assert "SO_DONTROUTE" in source
    assert '"224.0.0.1"' in source
    assert '"192.0.2.1"' not in source
    assert "ENETUNREACH" in source
    assert "EHOSTUNREACH" in source
    assert '"denied"' in source
    assert "EPERM" in source
    assert "EACCES" in source
