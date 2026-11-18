from __future__ import annotations

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/filesystem"
SCRIPT = ROOT / "scripts/prepare_filesystem_sensor_v01.sh"


def test_runtime_arms_only_after_all_three_hooks_and_scope_are_ready() -> None:
    source = (SOURCE / "filesystem_runtime_v01.c").read_text()
    producer = (SOURCE / "filesystem_open_v01.bpf.c").read_text()

    assert '"on_sys_enter_openat"' in source
    assert '"on_security_file_open"' in source
    assert '"on_sys_exit_openat"' in source
    assert source.index('state->links[2] = attach_tracepoint') < source.index(
        "kernel_config.target_cgroup_id"
    )
    assert 'map_fd(object, "ambit_scope")' in source
    assert "opened_id != config->target_cgroup_id" in source
    assert "aggregate_counters" in source
    for counter in (
        "syscall_entries_observed",
        "objects_enriched",
        "syscall_exits_observed",
        "kernel_operations_observed",
        "ring_reservation_failures",
        "pending_misses",
        "pending_update_failures",
    ):
        assert counter in source
    assert "input_boundary != 0U" in producer
    path_status = producer.index("object.dpath_status")
    path_tail = producer.index("canonicalize_resolved_path_tail(&object)", path_status)
    inode = producer.index("object.inode", path_status)
    assert path_status < path_tail < inode
    assert producer.index("object.dpath_status") < producer.index("object.inode")
    assert producer.index("object.inode") < producer.index("object.enriched = 1U")


def test_collector_is_continuous_signal_driven_and_fail_closed() -> None:
    source = (SOURCE / "filesystem_collector_v01.c").read_text()

    assert "#include <limits.h>" in source
    assert "value > INT_MAX" in source
    assert "SIGTERM" in source and "SIGINT" in source
    assert "while (runtime_status == AMBIT_FILESYSTEM_RUNTIME_OK && !stopping)" in source
    assert "O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW" in source
    assert "ambit_record_output_sync_v01(output.descriptor" in source
    assert "detected-incomplete" in source
    assert "syscall_entries_observed == kernel->kernel_operations_observed" in source
    assert "kernel->syscall_exits_observed - kernel->unadmitted_exits" in source
    assert "pending_update_failures == 0U" in source
    assert "READY_FD" in source


def test_build_script_publishes_fresh_provenanced_production_pair() -> None:
    source = SCRIPT.read_text()

    assert source.startswith("#!/bin/sh\nset -eu\n")
    assert "filesystem_open_v01.bpf.c" in source
    assert "filesystem_collector_v01.c" in source
    assert "filesystem_runtime_v01.c" in source
    assert "filesystem_bpf_load_v01.c" in source
    assert "filesystem_qualification_workload_v01.c" in source
    assert "filesystem-qualification-workload-v01" in source
    assert "calibration_cgroup_id_v01.c" in source
    assert "ambit-filesystem-cgroup-id-v01" in source
    assert "-target bpf" in source
    assert "-Wall -Wextra -Werror -pedantic" in source
    assert "pkg-config --cflags --libs libbpf" in source
    assert "refusing to replace existing staging directory" in source
    assert "collector_sha256=" in source
    assert "qualification_workload_sha256=" in source
    assert "cgroup_probe_sha256=" in source
    assert "bpf_object_sha256=" in source
    assert "sudo" not in source
    assert os.access(SCRIPT, os.X_OK)


def test_qualification_workload_uses_raw_openat_and_deterministic_profiles() -> None:
    source = (SOURCE / "filesystem_qualification_workload_v01.c").read_text()

    assert "syscall(SYS_openat" in source
    assert "pthread_create" in source and "pthread_join" in source
    assert "setresgid" in source and "setresuid" in source
    assert "O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW" in source
    assert '"concurrent-open"' in source
    assert '"rapid-thread-churn"' in source
    assert '"loss-sentinel"' in source
    assert '"interrupted-inflight"' in source
    assert "ambit.filesystem-qualification-workload/v0.1" in source
