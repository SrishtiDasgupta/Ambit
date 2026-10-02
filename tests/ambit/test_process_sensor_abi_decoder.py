"""Hostile-input contract tests for the process ring-buffer ABI decoder."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


HARNESS = r"""
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "abi_v01.h"
#include "decoder_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static void fill_bytes(ambit_u8 *destination, size_t count, ambit_u8 first)
{
    size_t index;
    for (index = 0; index < count; ++index)
        destination[index] = (ambit_u8)(first + index);
}

static void init_header(
    struct ambit_process_event_header_v01 *header,
    ambit_u16 record_type,
    ambit_u32 record_size
)
{
    memset(header, 0, sizeof(*header));
    header->abi_version = AMBIT_PROCESS_ABI_VERSION;
    header->record_type = record_type;
    header->record_size = record_size;
    header->boot_ns = 123456789U;
    header->cgroup_id = 4182U;
    header->cpu = 7U;
    header->pid = 1260U;
    header->tgid = 1250U;
    header->uid = 1001U;
    header->gid = 1002U;
    header->comm_len = 4U;
    header->comm[0] = 'w';
    header->comm[1] = 'k';
    header->comm[2] = 0xffU;
    header->comm[3] = 'r';
}

static void init_fork(struct ambit_process_fork_record_v01 *record)
{
    memset(record, 0, sizeof(*record));
    init_header(&record->header, AMBIT_PROCESS_RECORD_FORK, sizeof(*record));
    record->parent_pid = 1200U;
    record->child_pid = 1260U;
    record->parent_comm_len = 3U;
    record->child_comm_len = 4U;
    memcpy(record->parent_comm, "par", 3U);
    record->child_comm[0] = 'c';
    record->child_comm[1] = 'h';
    record->child_comm[2] = 0xfeU;
    record->child_comm[3] = 'd';
}

static void init_exec(struct ambit_process_exec_record_v01 *record)
{
    memset(record, 0, sizeof(*record));
    init_header(&record->header, AMBIT_PROCESS_RECORD_EXEC, sizeof(*record));
    record->pid = 1260U;
    record->old_pid = 1261U;
    record->filename_len = 5U;
    record->filename_truncated = 0U;
    record->filename[0] = '/';
    record->filename[1] = 'x';
    record->filename[2] = 0xffU;
    record->filename[3] = '/';
    record->filename[4] = 'y';
}

static void init_exit(struct ambit_process_exit_record_v01 *record)
{
    memset(record, 0, sizeof(*record));
    init_header(&record->header, AMBIT_PROCESS_RECORD_EXIT, sizeof(*record));
    record->pid = 1260U;
    record->priority = -20;
    record->comm_len = 4U;
    record->comm[0] = 'e';
    record->comm[1] = 'x';
    record->comm[2] = 0xfdU;
    record->comm[3] = 't';
}

static int valid_fork(void)
{
    struct ambit_process_fork_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_fork(&record);
    memset(&decoded, 0xa5, sizeof(decoded));
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_OK);
    CHECK(decoded.record_type == AMBIT_PROCESS_RECORD_FORK);
    CHECK(decoded.common.boot_ns == 123456789U);
    CHECK(decoded.common.cgroup_id == 4182U);
    CHECK(decoded.common.cpu == 7U);
    CHECK(decoded.common.pid == 1260U);
    CHECK(decoded.common.tgid == 1250U);
    CHECK(decoded.common.uid == 1001U);
    CHECK(decoded.common.gid == 1002U);
    CHECK(decoded.common.comm_len == 4U);
    CHECK(decoded.common.comm[2] == 0xffU);
    CHECK(decoded.event.fork.parent_pid == 1200U);
    CHECK(decoded.event.fork.child_pid == 1260U);
    CHECK(decoded.event.fork.parent_comm_len == 3U);
    CHECK(decoded.event.fork.child_comm_len == 4U);
    CHECK(decoded.event.fork.child_comm[2] == 0xfeU);
    return 0;
}

static int valid_exec(void)
{
    struct ambit_process_exec_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exec(&record);
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_OK);
    CHECK(decoded.record_type == AMBIT_PROCESS_RECORD_EXEC);
    CHECK(decoded.event.exec.pid == 1260U);
    CHECK(decoded.event.exec.old_pid == 1261U);
    CHECK(decoded.event.exec.filename_len == 5U);
    CHECK(decoded.event.exec.filename_truncated == 0U);
    CHECK(decoded.event.exec.filename[2] == 0xffU);
    return 0;
}

static int valid_truncated_exec(void)
{
    struct ambit_process_exec_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exec(&record);
    record.filename_len = AMBIT_PROCESS_EXEC_FILENAME_CAPACITY;
    record.filename_truncated = 1U;
    fill_bytes(record.filename, sizeof(record.filename), 1U);
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_OK);
    CHECK(decoded.event.exec.filename_len == AMBIT_PROCESS_EXEC_FILENAME_CAPACITY);
    CHECK(decoded.event.exec.filename_truncated == 1U);
    CHECK(decoded.event.exec.filename[511] == 0U);
    return 0;
}

static int valid_exit(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_OK);
    CHECK(decoded.record_type == AMBIT_PROCESS_RECORD_EXIT);
    CHECK(decoded.event.exit.pid == 1260U);
    CHECK(decoded.event.exit.priority == -20);
    CHECK(decoded.event.exit.comm_len == 4U);
    CHECK(decoded.event.exit.comm[2] == 0xfdU);
    return 0;
}

static int null_arguments(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    CHECK(ambit_process_decode_v01(NULL, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_NULL_ARGUMENT);
    CHECK(ambit_process_decode_v01(&record, sizeof(record), NULL) == AMBIT_PROCESS_DECODE_NULL_ARGUMENT);
    return 0;
}

static int short_header(void)
{
    ambit_u8 data[sizeof(struct ambit_process_event_header_v01) - 1U] = {0};
    struct ambit_process_decoded_event_v01 decoded;
    CHECK(ambit_process_decode_v01(data, sizeof(data), &decoded) == AMBIT_PROCESS_DECODE_TOO_SHORT);
    return 0;
}

static int unknown_version_and_type(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    record.header.abi_version = 2U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VERSION);
    init_exit(&record);
    record.header.record_type = 99U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RECORD_TYPE);
    return 0;
}

static int size_mismatch(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    record.header.record_size -= 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RECORD_SIZE);
    init_exit(&record);
    CHECK(ambit_process_decode_v01(&record, sizeof(record) - 1U, &decoded) == AMBIT_PROCESS_DECODE_RECORD_SIZE);
    return 0;
}

static int common_validation(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    record.header.reserved[1] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RESERVED);
    init_exit(&record);
    record.header.comm_len = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_LENGTH);
    init_exit(&record);
    record.header.comm[5] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_UNUSED_BYTES);
    init_exit(&record);
    record.header.pid = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_exit(&record);
    record.header.tgid = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    return 0;
}

static int fork_validation(void)
{
    struct ambit_process_fork_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_fork(&record);
    record.reserved[5] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RESERVED);
    init_fork(&record);
    record.parent_pid = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_fork(&record);
    record.child_comm_len = 17U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_LENGTH);
    init_fork(&record);
    record.parent_comm[4] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_UNUSED_BYTES);
    return 0;
}

static int exec_validation(void)
{
    struct ambit_process_exec_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exec(&record);
    record.reserved[3] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RESERVED);
    init_exec(&record);
    record.pid = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_exec(&record);
    record.filename_len = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_LENGTH);
    init_exec(&record);
    record.filename_truncated = 2U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_exec(&record);
    record.filename_truncated = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_exec(&record);
    record.filename[8] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_UNUSED_BYTES);
    return 0;
}

static int exit_validation(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    init_exit(&record);
    record.reserved[6] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_RESERVED);
    init_exit(&record);
    record.pid = 0U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VALUE);
    init_exit(&record);
    record.comm_len = 17U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_LENGTH);
    init_exit(&record);
    record.comm[6] = 1U;
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_UNUSED_BYTES);
    return 0;
}

static int failure_clears_output(void)
{
    struct ambit_process_exit_record_v01 record;
    struct ambit_process_decoded_event_v01 decoded;
    struct ambit_process_decoded_event_v01 zero = {0};
    init_exit(&record);
    record.header.abi_version = 2U;
    memset(&decoded, 0xa5, sizeof(decoded));
    CHECK(ambit_process_decode_v01(&record, sizeof(record), &decoded) == AMBIT_PROCESS_DECODE_VERSION);
    CHECK(memcmp(&decoded, &zero, sizeof(decoded)) == 0);
    return 0;
}

struct test_case { const char *name; int (*function)(void); };

int main(int argc, char **argv)
{
    size_t index;
    const struct test_case cases[] = {
        {"valid_fork", valid_fork},
        {"valid_exec", valid_exec},
        {"valid_truncated_exec", valid_truncated_exec},
        {"valid_exit", valid_exit},
        {"null_arguments", null_arguments},
        {"short_header", short_header},
        {"unknown_version_and_type", unknown_version_and_type},
        {"size_mismatch", size_mismatch},
        {"common_validation", common_validation},
        {"fork_validation", fork_validation},
        {"exec_validation", exec_validation},
        {"exit_validation", exit_validation},
        {"failure_clears_output", failure_clears_output},
    };
    if (argc != 2) return 2;
    for (index = 0; index < sizeof(cases) / sizeof(cases[0]); ++index) {
        if (strcmp(argv[1], cases[index].name) == 0)
            return cases[index].function();
    }
    fprintf(stderr, "unknown test case: %s\n", argv[1]);
    return 3;
}
"""


@pytest.fixture(scope="module")
def decoder_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_decoder")
    source = build_dir / "decoder_contract.c"
    executable = build_dir / "decoder_contract"
    source.write_text(HARNESS, encoding="utf-8")
    completed = subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            str(source),
            str(SENSOR_DIR / "decoder_v01.c"),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return executable


@pytest.mark.parametrize(
    "case",
    [
        "valid_fork",
        "valid_exec",
        "valid_truncated_exec",
        "valid_exit",
        "null_arguments",
        "short_header",
        "unknown_version_and_type",
        "size_mismatch",
        "common_validation",
        "fork_validation",
        "exec_validation",
        "exit_validation",
        "failure_clears_output",
    ],
)
def test_decoder_contract(decoder_harness: Path, case: str) -> None:
    completed = subprocess.run(
        [str(decoder_harness), case],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, (
        f"decoder contract case {case!r} failed at C source line "
        f"{completed.returncode}: {completed.stderr}"
    )
