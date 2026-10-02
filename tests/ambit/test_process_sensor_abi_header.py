"""Compile-time contract tests for the process sensor ring-buffer ABI v0.1."""

from __future__ import annotations

import subprocess
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
HEADER = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle/abi_v01.h"


def _compile_contract(tmp_path: Path, body: str) -> None:
    source = tmp_path / "abi_contract.c"
    executable = tmp_path / "abi_contract"
    source.write_text(
        '#include <stddef.h>\n#include "abi_v01.h"\n' + body,
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(HEADER.parent),
            str(source),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    subprocess.run([str(executable)], check=True)


def test_abi_constants_are_stable(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(AMBIT_PROCESS_ABI_VERSION == 1U, "ABI version changed");
_Static_assert(AMBIT_PROCESS_RECORD_FORK == 1U, "fork tag changed");
_Static_assert(AMBIT_PROCESS_RECORD_EXEC == 2U, "exec tag changed");
_Static_assert(AMBIT_PROCESS_RECORD_EXIT == 3U, "exit tag changed");
_Static_assert(AMBIT_PROCESS_COMM_CAPACITY == 16U, "comm capacity changed");
_Static_assert(
    AMBIT_PROCESS_EXEC_FILENAME_CAPACITY == 512U,
    "exec filename capacity changed"
);
int main(void) { return 0; }
""",
    )


def test_common_header_has_exact_portable_integer_layout(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(sizeof(struct ambit_process_event_header_v01) == 64U, "header size");
_Static_assert(offsetof(struct ambit_process_event_header_v01, abi_version) == 0U, "abi_version offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, record_type) == 2U, "record_type offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, record_size) == 4U, "record_size offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, boot_ns) == 8U, "boot_ns offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, cgroup_id) == 16U, "cgroup_id offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, cpu) == 24U, "cpu offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, pid) == 28U, "pid offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, tgid) == 32U, "tgid offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, uid) == 36U, "uid offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, gid) == 40U, "gid offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, comm_len) == 44U, "comm_len offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, reserved) == 45U, "reserved offset");
_Static_assert(offsetof(struct ambit_process_event_header_v01, comm) == 48U, "comm offset");
_Static_assert(sizeof(((struct ambit_process_event_header_v01 *)0)->abi_version) == 2U, "abi_version width");
_Static_assert(sizeof(((struct ambit_process_event_header_v01 *)0)->record_type) == 2U, "record_type width");
_Static_assert(sizeof(((struct ambit_process_event_header_v01 *)0)->record_size) == 4U, "record_size width");
_Static_assert(sizeof(((struct ambit_process_event_header_v01 *)0)->boot_ns) == 8U, "boot_ns width");
int main(void) { return 0; }
""",
    )


def test_fork_record_has_exact_layout(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(sizeof(struct ambit_process_fork_record_v01) == 112U, "fork size");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, header) == 0U, "fork header offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, parent_pid) == 64U, "parent_pid offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, child_pid) == 68U, "child_pid offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, parent_comm_len) == 72U, "parent_comm_len offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, child_comm_len) == 73U, "child_comm_len offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, reserved) == 74U, "fork reserved offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, parent_comm) == 80U, "parent_comm offset");
_Static_assert(offsetof(struct ambit_process_fork_record_v01, child_comm) == 96U, "child_comm offset");
int main(void) { return 0; }
""",
    )


def test_exec_record_has_exact_layout_and_explicit_truncation(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(sizeof(struct ambit_process_exec_record_v01) == 592U, "exec size");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, header) == 0U, "exec header offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, pid) == 64U, "exec pid offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, old_pid) == 68U, "old_pid offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, filename_len) == 72U, "filename_len offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, filename_truncated) == 74U, "truncation offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, reserved) == 75U, "exec reserved offset");
_Static_assert(offsetof(struct ambit_process_exec_record_v01, filename) == 80U, "filename offset");
_Static_assert(sizeof(((struct ambit_process_exec_record_v01 *)0)->filename_len) == 2U, "filename_len width");
_Static_assert(sizeof(((struct ambit_process_exec_record_v01 *)0)->filename_truncated) == 1U, "truncation width");
_Static_assert(sizeof(((struct ambit_process_exec_record_v01 *)0)->filename) == 512U, "filename capacity");
int main(void) { return 0; }
""",
    )


def test_exit_record_has_exact_layout(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(sizeof(struct ambit_process_exit_record_v01) == 96U, "exit size");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, header) == 0U, "exit header offset");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, pid) == 64U, "exit pid offset");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, priority) == 68U, "priority offset");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, comm_len) == 72U, "exit comm_len offset");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, reserved) == 73U, "exit reserved offset");
_Static_assert(offsetof(struct ambit_process_exit_record_v01, comm) == 80U, "exit comm offset");
int main(void) { return 0; }
""",
    )


def test_kernel_counter_map_value_has_exact_layout(tmp_path: Path) -> None:
    _compile_contract(
        tmp_path,
        r"""
_Static_assert(sizeof(struct ambit_process_kernel_counters_v01) == 24U, "counter size");
_Static_assert(offsetof(struct ambit_process_kernel_counters_v01, kernel_events_observed) == 0U, "observed offset");
_Static_assert(offsetof(struct ambit_process_kernel_counters_v01, ring_events_submitted) == 8U, "submitted offset");
_Static_assert(offsetof(struct ambit_process_kernel_counters_v01, ring_reservation_failures) == 16U, "reservation offset");
int main(void) { return 0; }
""",
    )


def test_header_is_usable_from_cpp_without_layout_changes(tmp_path: Path) -> None:
    source = tmp_path / "abi_contract.cpp"
    executable = tmp_path / "abi_contract_cpp"
    source.write_text(
        r"""
#include <cstddef>
#include "abi_v01.h"
static_assert(sizeof(ambit_process_event_header_v01) == 64U, "header size");
static_assert(sizeof(ambit_process_fork_record_v01) == 112U, "fork size");
static_assert(sizeof(ambit_process_exec_record_v01) == 592U, "exec size");
static_assert(sizeof(ambit_process_exit_record_v01) == 96U, "exit size");
static_assert(sizeof(ambit_process_kernel_counters_v01) == 24U, "counter size");
int main() { return 0; }
""",
        encoding="utf-8",
    )
    completed = subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(HEADER.parent),
            str(source),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    subprocess.run([str(executable)], check=True)
