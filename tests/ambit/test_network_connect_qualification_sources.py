from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ABI = ROOT / "src/ambit/sensors/network/connect_qualification_abi_v01.h"
BPF = ROOT / "src/ambit/sensors/network/network_connect_qualification_v01.bpf.c"
COLLECTOR = (
    ROOT / "src/ambit/sensors/network/network_connect_qualification_collector_v01.c"
)
BUILD = ROOT / "scripts/prepare_network_connect_qualification_v01.sh"


def test_connect_qualification_abi_freezes_the_first_real_collector_slice() -> None:
    source = ABI.read_text(encoding="utf-8")

    assert "AMBIT_NETWORK_CONNECT_QUALIFICATION_RECORD_BYTES_V01 128U" in source
    assert "target_cgroup_id" in source
    assert "network_namespace_inode" in source
    assert "socket_cookie" in source
    assert "remote_address" in source
    assert "_Static_assert" in source


def test_bpf_program_requires_both_syscall_and_socket_authority() -> None:
    source = BPF.read_text(encoding="utf-8")

    assert 'SEC("tracepoint/syscalls/sys_enter_connect")' in source
    assert 'SEC("fentry/security_socket_connect")' in source
    assert 'SEC("tracepoint/syscalls/sys_exit_connect")' in source
    assert "#include <bpf/bpf_tracing.h>" in source
    assert "int BPF_PROG(\n    on_security_socket_connect," in source
    assert "bpf_get_socket_cookie" in source
    assert "__sk_common.skc_net.net->ns.inum" in source
    assert "network_namespace_inode" in source
    assert "target_cgroup_id" in source
    assert "bpf_ringbuf_reserve" in source
    assert "bpf_map_delete_elem" in source
    assert "target_tgid" not in source


def test_collector_preserves_only_valid_fixed_abi_records_and_accounts_for_loss() -> None:
    source = COLLECTOR.read_text(encoding="utf-8")

    assert "O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW" in source
    assert "valid_record" in source
    assert "ring_buffer__new" in source
    assert '"on_security_socket_connect"' in source
    assert "aggregate_counters" in source
    assert "ring_reservation_failures == 0U" in source
    assert "pending_update_failures == 0U" in source
    assert "ambit.network-connect-qualification-terminal/v0.1" in source


def test_qualification_build_is_reproducible_and_keeps_privileged_parts_dynamic() -> None:
    source = BUILD.read_text(encoding="utf-8")

    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert '"${AMBIT_VMLINUX_H:?AMBIT_VMLINUX_H must name vmlinux.h}"' in source
    assert "-target bpf" in source
    assert "network_connect_qualification_v01.bpf.c" in source
    assert "network_connect_qualification_collector_v01.c" in source
    assert "network_qualification_connect_workload_v01.c" in source
    assert "calibration_cgroup_id_v01.c" in source
    assert "ambit-network-cgroup-id-v01" in source
    assert "-static" in source
    assert "pkg-config --cflags --libs libbpf" in source
