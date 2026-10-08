from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/filesystem"
BPF = SENSOR / "filesystem_capability_probe_v01.bpf.c"
PROBE = SENSOR / "filesystem_capability_probe_v01.c"
SCRIPT = ROOT / "scripts/prepare_filesystem_capability_probe_v01.sh"

CANDIDATES = (
    "ambit_probe_trace_enter_openat",
    "ambit_probe_trace_exit_openat",
    "ambit_probe_fentry_file_open_dpath",
    "ambit_probe_kprobe_file_open_dpath",
    "ambit_probe_lsm_file_open_dpath",
    "ambit_probe_fentry_vfs_read_dpath",
    "ambit_probe_fentry_vfs_write_dpath",
)


def test_probe_sources_freeze_the_exact_read_only_candidate_set() -> None:
    bpf = BPF.read_text()
    probe = PROBE.read_text()

    for candidate in CANDIDATES:
        assert candidate in bpf
        assert f'{{"{candidate}"' in probe
    assert 'SEC("tracepoint/syscalls/sys_enter_openat")' in bpf
    assert 'SEC("tracepoint/syscalls/sys_exit_openat")' in bpf
    assert 'SEC("fentry/security_file_open")' in bpf
    assert 'SEC("kprobe/security_file_open")' in bpf
    assert 'SEC("lsm/file_open")' in bpf
    assert 'SEC("fentry/vfs_read")' in bpf
    assert 'SEC("fentry/vfs_write")' in bpf
    assert bpf.count("bpf_d_path(") == 5
    assert bpf.count("char path[128] = {};") == 5
    assert "BPF_MAP_TYPE" not in bpf
    assert "bpf_map" not in bpf


def test_userspace_probe_loads_and_attaches_each_candidate_in_isolation() -> None:
    source = PROBE.read_text()
    assert "bpf_program__set_autoload" in source
    assert "error = bpf_program__set_autoload" in source
    assert "bpf_object__load" in source
    assert "bpf_program__attach" in source
    assert "bpf_link__destroy" in source
    assert "geteuid() != 0" in source
    assert "ambit.filesystem-capability-probe/v0.1" in source
    assert "supported" in source
    assert "open_status" in source
    assert "program_status" in source
    assert "load_status" in source
    assert "attach_status" in source
    assert "pin" not in source.lower()


def test_prepare_script_is_strict_and_does_not_run_the_privileged_probe() -> None:
    source = SCRIPT.read_text()
    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert '"${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"' in source
    assert 'build_label="${1:-v01}"' in source
    assert "filesystem-capability-probe-$build_label" in source
    assert "build_label=$build_label" in source
    assert "clang" in source
    assert "-target bpf" in source
    assert "pkg-config --cflags --libs libbpf" in source
    assert "filesystem-capability-probe-v01" in source
    assert "sudo" not in source
    assert "ansible" not in source
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="requires Linux BPF toolchain"
)
def test_probe_artifacts_build_on_the_calibrated_linux_host(tmp_path: Path) -> None:
    header_text = os.environ.get("AMBIT_VMLINUX_H")
    if not header_text:
        pytest.skip("set AMBIT_VMLINUX_H for the White Lion probe build")
    header = Path(header_text)
    if not header.is_file():
        pytest.fail(f"AMBIT_VMLINUX_H is not a file: {header}")
    generated = tmp_path / "vmlinux.h"
    generated.symlink_to(header.resolve())

    bpf_object = tmp_path / "filesystem_capability_probe_v01.bpf.o"
    compiled_bpf = subprocess.run(
        [
            "clang", "-g", "-O2", "-target", "bpf",
            "-D__TARGET_ARCH_x86", "-Wall", "-Werror",
            "-I", str(tmp_path), "-I", str(SENSOR),
            "-c", str(BPF), "-o", str(bpf_object),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compiled_bpf.returncode == 0, compiled_bpf.stderr

    flags = subprocess.run(
        ["pkg-config", "--cflags", "--libs", "libbpf"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert flags.returncode == 0, flags.stderr
    executable = tmp_path / "filesystem-capability-probe-v01"
    compiled_probe = subprocess.run(
        [
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
            str(PROBE), "-o", str(executable), *shlex.split(flags.stdout),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compiled_probe.returncode == 0, compiled_probe.stderr
    assert bpf_object.is_file()
    assert executable.is_file()
