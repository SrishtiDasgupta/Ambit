from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT_ROOT / "scripts" / "prepare_pilot_process_sensor_v01.sh"


def script_text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_build_is_strict_linux_only_and_requires_the_kernel_header() -> None:
    text = script_text()

    assert "set -euo pipefail" in text
    assert '[[ "$(uname -s)" != "Linux" ]]' in text
    assert 'AMBIT_VMLINUX_H must name the qualified vmlinux.h' in text
    for command in ("clang", "cc", "pkg-config", "sha256sum", "file"):
        assert f"{command}" in text
    assert "sudo" not in text


def test_build_compiles_the_exact_sensor_sources_with_strict_flags() -> None:
    text = script_text()

    assert "process_lifecycle_v01.bpf.c" in text
    assert "collector_main_v01.c" in text
    assert "collector_v01.c" in text
    assert "bpf_runtime_v01.c" in text
    assert "stream_writer_v01.c" in text
    assert "-target" in text
    assert "bpf" in text
    assert "-D__TARGET_ARCH_x86" in text
    assert text.count("    -O2 \\\n") == 1
    assert "-Wall" in text
    assert "-Wextra" in text
    assert "-Werror" in text
    assert "pkg-config --cflags --libs libbpf" in text
    assert "-lcrypto" in text


def test_build_publishes_a_fresh_pair_and_provenance_without_replacement() -> None:
    text = script_text()

    assert 'STAGING_DIRECTORY="$PROJECT_ROOT/build/pilot-process-sensor-v01"' in text
    assert "ambit-process-collector-v01" in text
    assert "process_lifecycle_v01.bpf.o" in text
    assert "process-sensor-build-provenance.txt" in text
    assert "refusing to replace existing staging directory" in text
    assert "mktemp -d" in text
    assert 'mv "$TEMPORARY_DIRECTORY" "$STAGING_DIRECTORY"' in text
    assert 'chmod 0555 "$COLLECTOR"' in text
    assert 'chmod 0444 "$BPF_OBJECT" "$PROVENANCE"' in text
    assert "collector_sha256=" in text
    assert "bpf_object_sha256=" in text
    assert 'echo "header_sha256=' in text
