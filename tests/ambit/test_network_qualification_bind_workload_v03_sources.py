from __future__ import annotations

from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[2]
    / "src/ambit/sensors/network/network_qualification_bind_workload_v03.c"
)


def test_bind_workload_covers_all_frozen_bind_profiles_and_gates_the_only_bind() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    for profile in (
        "bind-ipv4-tcp-success",
        "bind-ipv6-tcp-success",
        "bind-unix-pathname-success",
    ):
        assert profile in source
    assert source.count("bind(descriptor, address, address_length)") == 1
    assert 'release != \'R\'' in source
    assert '\\"operation\\\":\\\"bind\\\"' in source
    assert "SO_COOKIE" in source
    assert "#ifndef SO_COOKIE" in source
    assert "#define SO_COOKIE 57" in source
    assert 'stat("/proc/self/ns/net"' in source


def test_bind_workload_uses_strict_compile_and_evidence_primitives() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert "O_EXCL" in source
    assert "O_NOFOLLOW" in source
    assert "fsync(output)" in source
    assert "finished_ns < started_ns" in source
