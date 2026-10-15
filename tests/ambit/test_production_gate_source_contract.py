from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).parents[2]
GATE = ROOT / "src" / "ambit" / "production_gate"
PILOT_SUPPORT = ROOT / "src" / "ambit" / "pilot_gate"
SCRIPT = ROOT / "scripts" / "prepare_production_gate_v01.sh"
PRODUCTION_SOURCES = (
    "gate_main_v01.c",
    "gate_json_v01.c",
    "gate_json_v01.h",
)
FROZEN_SUPPORT = (
    "gate_identity_linux_v01.c",
    "gate_identity_linux_v01.h",
    "gate_store_v01.c",
    "gate_store_v01.h",
    "gate_wait_v01.c",
    "gate_wait_v01.h",
)


def test_production_gate_sources_are_explicit_and_nonempty() -> None:
    for name in PRODUCTION_SOURCES:
        path = GATE / name
        assert path.is_file(), f"missing production gate source: {path}"
        assert path.read_bytes(), f"empty production gate source: {path}"
    for name in FROZEN_SUPPORT:
        path = PILOT_SUPPORT / name
        assert path.is_file(), f"missing frozen Linux support source: {path}"


def test_production_gate_does_not_use_the_pilot_protocol_or_a_shell() -> None:
    combined = "\n".join(
        (GATE / name).read_text(encoding="utf-8")
        for name in PRODUCTION_SOURCES
        if name.endswith(".c")
    )

    assert "ambit.production-workload-barrier/v0.1" in combined
    assert "ambit.pilot-barrier" not in combined
    for forbidden in (
        "system(",
        "popen(",
        "execl(",
        "execlp(",
        "execvp(",
        '"/bin/sh"',
        '"/bin/bash"',
    ):
        assert forbidden not in combined
    assert "execve(" in combined


def test_production_gate_freezes_the_seven_channel_release_boundary() -> None:
    source = (GATE / "gate_json_v01.c").read_text(encoding="utf-8")

    for channel in (
        "process-lifecycle",
        "filesystem",
        "network-service",
        "credential-context",
        "slurm",
        "apptainer",
        "device-accelerator",
    ):
        assert f'"{channel}"' in source
    for field in (
        "compatibility_epoch_id",
        "compatibility_manifest_sha256",
        "subject_sha256",
        "sif_sha256",
        "command_argv",
        "channel_preconditions",
    ):
        assert f'"{field}"' in source
    assert "json_tokener_parse_ex" in source
    assert "json_object_from_file" not in source


def test_static_production_gate_build_is_fail_closed_and_reproducible() -> None:
    text = SCRIPT.read_text(encoding="utf-8")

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
        "-D_POSIX_C_SOURCE=200809L",
        "-static",
        "pkg-config --cflags --static json-c openssl",
        "pkg-config --libs --static json-c openssl",
        "statically linked",
        "source_sha256",
        "support_source_sha256",
        "ambit-production-gate-v01",
    ):
        assert value in text

