from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/network"
ABI = SOURCE / "connect_calibration_abi_v01.h"
BPF = SOURCE / "network_connect_calibration_v01.bpf.c"
RUNNER = SOURCE / "network_connect_calibration_v01.c"
WORKLOAD = SOURCE / "network_connect_workload_v01.c"
SCRIPT = ROOT / "scripts/prepare_network_connect_calibration_v01.sh"


def test_abi_and_bpf_freeze_one_connect_entry_exit_join() -> None:
    abi = ABI.read_text()
    bpf = BPF.read_text()
    assert "AMBIT_NETWORK_CONNECT_CALIBRATION_RECORD_BYTES_V01 120U" in abi
    assert "_Static_assert" in abi
    assert 'SEC("tracepoint/syscalls/sys_enter_connect")' in bpf
    assert 'SEC("tracepoint/syscalls/sys_exit_connect")' in bpf
    assert "target_cgroup_id" in bpf
    assert "target_tgid" in bpf
    assert "bpf_probe_read_user" in bpf
    assert "bpf_ringbuf_reserve" in bpf
    assert "bpf_map_delete_elem" in bpf
    assert "AF_INET" in bpf
    assert "filename" not in bpf


def test_static_workload_performs_one_explicit_ipv4_connect() -> None:
    source = WORKLOAD.read_text()
    assert source.count("connect(") == 1
    assert "AF_INET" in source
    assert "SOCK_STREAM" in source
    assert "127.0.0.1" in source
    assert "O_CREAT | O_EXCL" in source
    assert "getaddrinfo" not in source


def test_runner_uses_private_gate_and_exactly_one_record() -> None:
    source = RUNNER.read_text()
    assert "= {}" not in source
    assert source.index('"on_sys_exit_connect"') < source.index('"on_sys_enter_connect"')
    assert "pipe2(workload_gate, O_CLOEXEC)" in source
    assert "config.target_tgid = (ambit_net_u32)workload_pid" in source
    assert "record_count != 1U" in source
    assert "ring_reservation_failures" in source
    assert "pending_misses" in source
    assert "O_CREAT | O_EXCL" in source
    assert "ambit.network-connect-calibration/v0.1" in source


def test_build_script_is_strict_and_builds_separate_artifacts() -> None:
    source = SCRIPT.read_text()
    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert '"${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"' in source
    assert "-target bpf" in source
    assert "-static" in source
    assert "pkg-config --cflags --libs libbpf" in source
    assert "sudo" not in source
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux BPF toolchain")
def test_connect_calibration_artifacts_build_on_linux(tmp_path: Path) -> None:
    header_text = os.environ.get("AMBIT_VMLINUX_H")
    if not header_text:
        pytest.skip("set AMBIT_VMLINUX_H for the White Lion calibration build")
    header = Path(header_text)
    if not header.is_file():
        pytest.fail(f"AMBIT_VMLINUX_H is not a file: {header}")
    (tmp_path / "vmlinux.h").symlink_to(header.resolve())
    bpf_object = tmp_path / "network_connect_calibration_v01.bpf.o"
    compiled_bpf = subprocess.run(
        ["clang", "-g", "-O2", "-target", "bpf", "-D__TARGET_ARCH_x86", "-Wall", "-Werror", "-I", str(tmp_path), "-I", str(SOURCE), "-c", str(BPF), "-o", str(bpf_object)],
        capture_output=True, text=True, check=False,
    )
    assert compiled_bpf.returncode == 0, compiled_bpf.stderr
    flags = subprocess.run(["pkg-config", "--cflags", "--libs", "libbpf"], capture_output=True, text=True, check=False)
    assert flags.returncode == 0, flags.stderr
    runner = tmp_path / "network-connect-calibration-v01"
    compiled_runner = subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", str(SOURCE), str(RUNNER), "-o", str(runner), *shlex.split(flags.stdout)],
        capture_output=True, text=True, check=False,
    )
    assert compiled_runner.returncode == 0, compiled_runner.stderr
    workload = tmp_path / "network-connect-workload-v01"
    compiled_workload = subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-static", str(WORKLOAD), "-o", str(workload)],
        capture_output=True, text=True, check=False,
    )
    assert compiled_workload.returncode == 0, compiled_workload.stderr
