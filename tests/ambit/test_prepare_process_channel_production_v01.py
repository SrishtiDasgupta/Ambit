from pathlib import Path


SCRIPT = Path("scripts/prepare_process_channel_production_v01.sh")


def test_process_production_build_is_strict_complete_and_non_overwriting() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "set -eu" in text
    assert "process channel production preparation requires Linux" in text
    assert "AMBIT_VMLINUX_H must be a regular non-symlink file" in text
    assert "refusing to replace existing staging directory" in text
    for artifact in (
        "ambit-process-collector-v01",
        "process_lifecycle_v01.bpf.o",
        "process-stress-workload-v01",
        "ambit-calibration-launch-v01",
        "ambit-calibration-cgroup-id-v01",
        "build-provenance.txt",
        "runtime-source-SHA256SUMS",
    ):
        assert artifact in text
    assert "-target bpf" in text
    assert "-D__TARGET_ARCH_x86" in text
    assert "-Wall -Wextra -Werror -pedantic" in text
    assert "pkg-config --cflags --libs libbpf" in text
    assert "-lcrypto" in text
    assert 'mv "$temporary_directory" "$staging_directory"' in text


def test_process_production_build_normalizes_debug_paths_and_records_sources() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "-fdebug-prefix-map=$temporary_directory=/build/ambit-process-channel" in text
    assert "-fdebug-prefix-map=$project_root=/src/ambit" in text
    assert "SOURCE_DATE_EPOCH=0" in text
    assert "find src/ambit/sensors/process_lifecycle -type f" in text
    assert "sort" in text
    assert "sha256sum" in text
