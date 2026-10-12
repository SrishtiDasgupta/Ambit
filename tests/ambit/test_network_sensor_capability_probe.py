from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"
BPF = SENSOR / "network_capability_probe_v01.bpf.c"
PROBE = SENSOR / "network_capability_probe_v01.c"
SCRIPT = ROOT / "scripts/prepare_network_capability_probe_v01.sh"

CANDIDATES = (
    "ambit_probe_trace_enter_connect_sockaddr",
    "ambit_probe_trace_exit_connect",
    "ambit_probe_trace_enter_bind_sockaddr",
    "ambit_probe_trace_exit_bind",
    "ambit_probe_trace_enter_listen",
    "ambit_probe_trace_exit_listen",
    "ambit_probe_trace_enter_accept4",
    "ambit_probe_trace_exit_accept4",
    "ambit_probe_trace_enter_sendto_sockaddr",
    "ambit_probe_trace_exit_sendto",
    "ambit_probe_trace_enter_recvfrom",
    "ambit_probe_trace_exit_recvfrom",
    "ambit_probe_trace_enter_shutdown",
    "ambit_probe_trace_exit_shutdown",
    "ambit_probe_fentry_security_socket_bind_sockaddr",
    "ambit_probe_fentry_security_socket_connect_sockaddr",
    "ambit_probe_fentry_security_socket_listen",
    "ambit_probe_fentry_security_socket_accept",
    "ambit_probe_fentry_security_socket_sendmsg",
    "ambit_probe_fentry_security_socket_recvmsg",
    "ambit_probe_fentry_security_socket_shutdown",
    "ambit_probe_lsm_socket_bind_sockaddr",
    "ambit_probe_lsm_socket_connect_sockaddr",
    "ambit_probe_lsm_socket_listen",
    "ambit_probe_lsm_socket_accept",
    "ambit_probe_lsm_socket_sendmsg",
    "ambit_probe_lsm_socket_recvmsg",
    "ambit_probe_lsm_socket_shutdown",
)


def test_probe_sources_freeze_the_exact_read_only_candidate_set() -> None:
    bpf = BPF.read_text()
    probe = PROBE.read_text()
    for candidate in CANDIDATES:
        assert candidate in bpf
        assert f'{{"{candidate}"' in probe
    assert bpf.count("bpf_probe_read_user(") == 1
    assert bpf.count("probe_user_sockaddr(") == 4
    assert bpf.count("bpf_probe_read_kernel(") == 1
    assert bpf.count("probe_kernel_sockaddr(") == 5
    assert "BPF_MAP_TYPE" not in bpf
    assert "bpf_map" not in bpf


def test_userspace_probe_loads_and_attaches_each_candidate_in_isolation() -> None:
    source = PROBE.read_text()
    for token in (
        "bpf_program__set_autoload",
        "bpf_object__load",
        "bpf_program__attach",
        "bpf_link__destroy",
        "geteuid() != 0",
        "ambit.network-capability-probe/v0.1",
        "load-attach-and-minimal-sockaddr-read",
        "not-tested-by-kernel-hook-probe",
    ):
        assert token in source
    assert "pin" not in source.lower()


def test_prepare_script_is_strict_and_unprivileged() -> None:
    source = SCRIPT.read_text()
    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert '"${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"' in source
    assert 'build_label="${1:-v01}"' in source
    assert "network-capability-probe-$build_label" in source
    assert "-target bpf" in source
    assert "pkg-config --cflags --libs libbpf" in source
    assert "sudo" not in source
    assert "ansible" not in source
    assert os.access(SCRIPT, os.X_OK)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux BPF toolchain")
def test_probe_artifacts_build_on_the_calibrated_linux_host(tmp_path: Path) -> None:
    header_text = os.environ.get("AMBIT_VMLINUX_H")
    if not header_text:
        pytest.skip("set AMBIT_VMLINUX_H for the White Lion probe build")
    header = Path(header_text)
    if not header.is_file():
        pytest.fail(f"AMBIT_VMLINUX_H is not a file: {header}")
    generated = tmp_path / "vmlinux.h"
    generated.symlink_to(header.resolve())
    bpf_object = tmp_path / "network_capability_probe_v01.bpf.o"
    compiled_bpf = subprocess.run(
        ["clang", "-g", "-O2", "-target", "bpf", "-D__TARGET_ARCH_x86", "-Wall", "-Werror", "-I", str(tmp_path), "-I", str(SENSOR), "-c", str(BPF), "-o", str(bpf_object)],
        capture_output=True, text=True, check=False,
    )
    assert compiled_bpf.returncode == 0, compiled_bpf.stderr
    flags = subprocess.run(["pkg-config", "--cflags", "--libs", "libbpf"], capture_output=True, text=True, check=False)
    assert flags.returncode == 0, flags.stderr
    executable = tmp_path / "network-capability-probe-v01"
    compiled_probe = subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic", str(PROBE), "-o", str(executable), *shlex.split(flags.stdout)],
        capture_output=True, text=True, check=False,
    )
    assert compiled_probe.returncode == 0, compiled_probe.stderr
