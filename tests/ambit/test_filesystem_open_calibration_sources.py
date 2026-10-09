from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/filesystem"
ABI = SOURCE / "open_calibration_abi_v01.h"
BPF = SOURCE / "filesystem_open_calibration_v01.bpf.c"
RUNNER = SOURCE / "filesystem_open_calibration_v01.c"
WORKLOAD = SOURCE / "filesystem_open_workload_v01.c"
SCRIPT = ROOT / "scripts/prepare_filesystem_open_calibration_v01.sh"


def test_abi_and_bpf_freeze_one_thread_scoped_three_stage_join() -> None:
    abi = ABI.read_text()
    bpf = BPF.read_text()

    assert "AMBIT_FILESYSTEM_OPEN_CALIBRATION_RECORD_BYTES_V01 656U" in abi
    assert "_Static_assert" in abi
    assert 'SEC("tracepoint/syscalls/sys_enter_openat")' in bpf
    assert 'SEC("fentry/security_file_open")' in bpf
    assert 'SEC("tracepoint/syscalls/sys_exit_openat")' in bpf
    assert "bpf_get_current_pid_tgid" in bpf
    assert "BPF_MAP_TYPE_HASH" in bpf
    assert "ambit_fs_open_pending_entry" in bpf
    assert "ambit_fs_open_pending_object" in bpf
    assert (
        "struct ambit_filesystem_open_calibration_record_v01 pending"
        not in bpf
    )
    assert "bpf_get_current_cgroup_id" in bpf
    assert "target_cgroup_id" in bpf
    assert "target_tgid" in bpf
    assert "bpf_d_path" in bpf
    assert "canonicalize_resolved_path_tail" in bpf
    assert "object->resolved_path[index] = 0U" in bpf
    assert "bpf_ringbuf_reserve" in bpf
    assert "bpf_map_delete_elem" in bpf
    exit_handler = bpf.split(
        'SEC("tracepoint/syscalls/sys_exit_openat")', 1
    )[1]
    assert exit_handler.index("matched_target(cgroup_id") < exit_handler.index(
        "pending_misses++"
    )
    assert "filename_filter" not in bpf
    assert "target_path" not in bpf


def test_static_workload_performs_one_explicit_openat_without_path_filtering() -> None:
    source = WORKLOAD.read_text()

    assert source.count("SYS_openat") == 1
    assert "AT_FDCWD" in source
    assert "O_RDONLY | O_CLOEXEC" in source
    assert "open(" not in source
    assert "fopen(" not in source


def test_runner_attaches_entry_last_and_requires_exactly_one_record() -> None:
    source = RUNNER.read_text()

    assert "= {}" not in source
    assert source.index('"on_security_file_open"') < source.index(
        '"on_sys_enter_openat"'
    )
    assert source.index('"on_sys_exit_openat"') < source.index(
        '"on_sys_enter_openat"'
    )
    assert source.index("entry_link = attach_tracepoint") < source.index(
        "config.target_cgroup_id = target_cgroup_id"
    )
    assert "pipe2(workload_gate, O_CLOEXEC)" in source
    assert "config.target_tgid = (ambit_fs_u32)workload_pid" in source
    assert source.index("config.target_tgid =") < source.index(
        "write(workload_gate[1]"
    )
    assert "formula_failure" in source
    assert r'\"entries_observed\"' in source
    assert r'\"pending_misses\"' in source
    assert "record_count != 1U" in source
    assert "ring_reservation_failures" in source
    assert "pending_misses" in source
    assert "O_CREAT | O_EXCL" in source
    assert "filesystem-open-calibration/v0.1" in source


def test_build_script_requires_linux_and_builds_separate_artifacts() -> None:
    source = SCRIPT.read_text()

    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert '"${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"' in source
    assert "-target bpf" in source
    assert "-static" in source
    assert "pkg-config --cflags --libs libbpf" in source
    assert "sudo" not in source
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="requires Linux BPF toolchain"
)
def test_open_calibration_artifacts_build_on_calibrated_linux(
    tmp_path: Path,
) -> None:
    header_text = os.environ.get("AMBIT_VMLINUX_H")
    if not header_text:
        pytest.skip("set AMBIT_VMLINUX_H for the White Lion calibration build")
    header = Path(header_text)
    if not header.is_file():
        pytest.fail(f"AMBIT_VMLINUX_H is not a file: {header}")
    (tmp_path / "vmlinux.h").symlink_to(header.resolve())

    bpf_object = tmp_path / "filesystem_open_calibration_v01.bpf.o"
    compiled_bpf = subprocess.run(
        [
            "clang", "-g", "-O2", "-target", "bpf",
            "-D__TARGET_ARCH_x86", "-Wall", "-Werror",
            "-I", str(tmp_path), "-I", str(SOURCE),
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
    runner = tmp_path / "filesystem-open-calibration-v01"
    compiled_runner = subprocess.run(
        [
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-I", str(SOURCE), str(RUNNER), "-o", str(runner),
            *shlex.split(flags.stdout),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compiled_runner.returncode == 0, compiled_runner.stderr

    workload = tmp_path / "filesystem-open-workload-v01"
    compiled_workload = subprocess.run(
        [
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-static", str(WORKLOAD), "-o", str(workload),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compiled_workload.returncode == 0, compiled_workload.stderr
