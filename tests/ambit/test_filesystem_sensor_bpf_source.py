from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/filesystem"
ABI = SOURCE / "filesystem_abi_v01.h"
BPF = SOURCE / "filesystem_open_v01.bpf.c"


def test_production_abi_freezes_continuous_open_transport() -> None:
    source = ABI.read_text(encoding="utf-8")

    assert "AMBIT_FILESYSTEM_RECORD_BYTES_V01 672U" in source
    assert "syscall_entries_observed" in source
    assert "kernel_operations_observed" in source
    assert "pending_misses" in source
    assert "pending_update_failures" in source
    assert "comm[AMBIT_FILESYSTEM_COMM_CAPACITY_V01]" in source
    assert "_Static_assert" in source


def test_production_bpf_is_job_scoped_loss_aware_and_path_agnostic() -> None:
    source = BPF.read_text(encoding="utf-8")

    assert 'SEC("tracepoint/syscalls/sys_enter_openat")' in source
    assert 'SEC("fentry/security_file_open")' in source
    assert 'SEC("tracepoint/syscalls/sys_exit_openat")' in source
    assert "BPF_MAP_TYPE_CGROUP_ARRAY" in source
    assert "bpf_current_task_under_cgroup" in source
    assert "AMBIT_FILESYSTEM_SCOPE_TARGET_AND_DESCENDANTS_V01" in source
    assert "target_tgid" not in source
    assert "filename_filter" not in source
    assert "target_path" not in source
    assert "canonicalize_resolved_path_tail" in source
    assert "canonicalize_comm" in source
    exit_handler = source.split(
        'SEC("tracepoint/syscalls/sys_exit_openat")', 1
    )[1]
    assert exit_handler.index("matched_scope(cgroup_id)") < exit_handler.index(
        "unadmitted_exits++"
    )
    assert "kernel_operations_observed++" in exit_handler
    assert "bpf_ringbuf_reserve" in exit_handler

