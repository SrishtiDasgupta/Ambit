from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
ABI = ROOT / "src/ambit/sensors/network/connect_qualification_abi_v01.h"
BPF = ROOT / "src/ambit/sensors/network/network_connect_qualification_v01.bpf.c"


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
    assert "bpf_get_socket_cookie" in source
    assert "network_namespace_inode" in source
    assert "target_cgroup_id" in source
    assert "bpf_ringbuf_reserve" in source
    assert "bpf_map_delete_elem" in source
    assert "target_tgid" not in source
