from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]
SOURCE = (
    ROOT
    / "src"
    / "ambit"
    / "production_workload"
    / "production_qualification_workload_v01.c"
)
SCRIPT = ROOT / "scripts" / "prepare_production_qualification_workload_v01.sh"


def test_workload_is_gate_compatible_and_derives_its_kernel_identity() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert "ambit.network-channel-qualification-workload/v0.1" in source
    assert '"/proc/self/cgroup"' in source
    assert '"/proc/self/ns/net"' in source
    assert '"/sys/fs/cgroup"' in source
    assert "name_to_handle_at" in source
    assert "CGROUP2_SUPER_MAGIC" in source
    assert "SO_COOKIE" in source
    assert "O_EXCL" in source
    assert "O_NOFOLLOW" in source
    assert "fsync" in source
    assert "READY_FD" not in source
    assert "RELEASE_FD" not in source
    assert "system(" not in source
    assert "popen(" not in source


def test_workload_freezes_the_exact_dns_and_tcp_operations() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    for value in (
        "'p', 'r', 'o', 'd', 'u', 'c', 't', 'i', 'o', 'n'",
        "'a', 'm', 'b', 'i', 't'",
        "'t', 'e', 's', 't'",
        "QUERY_BYTES 39U",
        "RESPONSE_BYTES 55U",
        "sendto(",
        "recvfrom(",
        "connect(",
        "shutdown(",
        "SHUT_RDWR",
    ):
        assert value in source


def test_workload_has_one_exact_post_truth_timeout_mode() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert '"--hold-after-truth"' in source
    assert "for (;;)" in source
    assert "pause();" in source
    assert source.index("publish_truth(") < source.rindex("pause();")


def test_workload_builder_is_strict_static_and_write_once() -> None:
    script = SCRIPT.read_text(encoding="utf-8")

    for value in (
        "set -euo pipefail",
        "umask 077",
        "refusing to replace existing staging directory",
        "mktemp -d",
        "-std=c11",
        "-O2",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-static",
        "statically linked",
        "production_qualification_workload_v01.c",
        "ambit-production-qualification-workload-v01",
        "source_sha256=",
        "workload_sha256=",
    ):
        assert value in script
