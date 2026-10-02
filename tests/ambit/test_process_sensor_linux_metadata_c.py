"""Tests for the Linux metadata provider core using injected OS operations."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


HARNESS = r"""
#include <stdint.h>
#include <string.h>

#include "linux_metadata_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

struct fake_os {
    int fail_operation;
    int operation;
    int cgroup_calls;
};

static int fail_now(struct fake_os *os)
{
    os->operation++;
    return os->fail_operation == os->operation;
}

static int hostname(void *opaque, char *output, size_t capacity)
{
    struct fake_os *os = opaque;
    if (fail_now(os)) return -1;
    if (capacity < 17U) return -1;
    memcpy(output, "white-lion-node3", 17U);
    return 0;
}

static int read_text(
    void *opaque, const char *path, char *output, size_t capacity
)
{
    struct fake_os *os = opaque;
    static const char boot[] = "292742ba-1227-4ef5-972e-12856c2032cd\n";
    if (fail_now(os)) return -1;
    if (strcmp(path, "/proc/sys/kernel/random/boot_id") != 0) return -1;
    if (capacity < sizeof(boot)) return -1;
    memcpy(output, boot, sizeof(boot));
    return 0;
}

static int kernel_release(void *opaque, char *output, size_t capacity)
{
    struct fake_os *os = opaque;
    static const char release[] = "5.15.0-194-generic";
    if (fail_now(os)) return -1;
    if (capacity < sizeof(release)) return -1;
    memcpy(output, release, sizeof(release));
    return 0;
}

static int sha256_file(
    void *opaque, const char *path, char output[AMBIT_PROCESS_SHA256_CAPACITY]
)
{
    struct fake_os *os = opaque;
    char fill;
    if (fail_now(os)) return -1;
    if (strcmp(path, "/proc/self/exe") == 0) fill = 'a';
    else if (strcmp(path, "/sys/kernel/btf/vmlinux") == 0) fill = 'b';
    else return -1;
    memset(output, fill, 64U);
    output[64] = '\0';
    return 0;
}

static int clock_sample(
    void *opaque,
    enum ambit_process_linux_clock_v01 clock,
    ambit_u64 *seconds,
    ambit_u32 *nanoseconds
)
{
    struct fake_os *os = opaque;
    if (fail_now(os)) return -1;
    if (clock == AMBIT_PROCESS_LINUX_CLOCK_BOOTTIME) {
        *seconds = 10U;
        *nanoseconds = 42U;
    } else if (clock == AMBIT_PROCESS_LINUX_CLOCK_REALTIME) {
        *seconds = 0U;
        *nanoseconds = 123456789U;
    } else return -1;
    return 0;
}

static int random_bytes(void *opaque, ambit_u8 *output, size_t length)
{
    struct fake_os *os = opaque;
    size_t index;
    if (fail_now(os)) return -1;
    if (length != 16U) return -1;
    for (index = 0U; index < length; ++index)
        output[index] = (ambit_u8)index;
    return 0;
}

static int process_identity(
    void *opaque, ambit_u32 *pid, ambit_u32 *euid
)
{
    struct fake_os *os = opaque;
    if (fail_now(os)) return -1;
    *pid = 2401U;
    *euid = 0U;
    return 0;
}

static int cgroup_id(
    void *opaque, const char *path, ambit_u64 *result
)
{
    struct fake_os *os = opaque;
    os->cgroup_calls++;
    if (fail_now(os)) return -1;
    if (strcmp(path, "/system.slice/slurmstepd.scope/job_14109/step_0") != 0)
        return -1;
    *result = 4182U;
    return 0;
}

static struct ambit_process_linux_metadata_ops_v01 operations(void)
{
    const struct ambit_process_linux_metadata_ops_v01 value = {
        .hostname = hostname,
        .read_text = read_text,
        .kernel_release = kernel_release,
        .sha256_file = sha256_file,
        .clock_sample = clock_sample,
        .random_bytes = random_bytes,
        .process_identity = process_identity,
        .cgroup_id = cgroup_id
    };
    return value;
}

static struct ambit_process_metadata_config_v01 config(void)
{
    const struct ambit_process_metadata_config_v01 value = {
        .cluster_name = "white-lion",
        .sensor_name = "ambit-process-lifecycle-sensor",
        .sensor_version = "0.1",
        .scope_type = AMBIT_PROCESS_SCOPE_CGROUP_V2,
        .scope_match = AMBIT_PROCESS_SCOPE_EXACT,
        .ring_buffer_capacity_bytes = 1048576U,
        .drain_interval_microseconds = 10000U,
        .target_cgroup_path =
            "/system.slice/slurmstepd.scope/job_14109/step_0"
    };
    return value;
}

static int valid(void)
{
    struct fake_os os = {0};
    struct ambit_process_linux_metadata_ops_v01 ops = operations();
    struct ambit_process_linux_metadata_v01 linux_provider;
    struct ambit_process_metadata_provider_v01 provider;
    struct ambit_process_acquired_context_v01 acquired;
    struct ambit_process_metadata_config_v01 cfg = config();

    CHECK(ambit_process_linux_metadata_init_v01(
        &linux_provider, &ops, &os, &provider
    ) == AMBIT_PROCESS_LINUX_METADATA_OK);
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &provider, &linux_provider, &acquired
    ) == AMBIT_PROCESS_METADATA_OK);
    CHECK(os.operation == 10);
    CHECK(os.cgroup_calls == 1);
    CHECK(strcmp(acquired.record.node_name, "white-lion-node3") == 0);
    CHECK(strcmp(acquired.record.boot_id,
        "292742ba-1227-4ef5-972e-12856c2032cd") == 0);
    CHECK(strcmp(acquired.record.sensor_instance_id,
        "process-sensor:00010203-0405-4607-8809-0a0b0c0d0e0f") == 0);
    CHECK(strcmp(acquired.record.started_at_utc,
        "1970-01-01T00:00:00.123456Z") == 0);
    CHECK(acquired.record.started_boot_ns == 10000000042ULL);
    CHECK(acquired.record.target_cgroup_id == 4182U);
    CHECK(acquired.record.drain_interval_microseconds == 10000U);
    return 0;
}

static int failures(void)
{
    int operation;
    struct ambit_process_linux_metadata_ops_v01 ops = operations();
    struct ambit_process_linux_metadata_v01 linux_provider;
    struct ambit_process_metadata_provider_v01 provider;
    struct ambit_process_acquired_context_v01 acquired;
    struct ambit_process_metadata_config_v01 cfg = config();

    CHECK(ambit_process_linux_metadata_init_v01(
        NULL, &ops, NULL, &provider
    ) == AMBIT_PROCESS_LINUX_METADATA_NULL_ARGUMENT);
    ops.hostname = NULL;
    CHECK(ambit_process_linux_metadata_init_v01(
        &linux_provider, &ops, NULL, &provider
    ) == AMBIT_PROCESS_LINUX_METADATA_NULL_ARGUMENT);
    ops = operations();

    for (operation = 1; operation <= 10; ++operation) {
        struct fake_os os = {0};
        os.fail_operation = operation;
        CHECK(ambit_process_linux_metadata_init_v01(
            &linux_provider, &ops, &os, &provider
        ) == AMBIT_PROCESS_LINUX_METADATA_OK);
        CHECK(ambit_process_acquire_context_v01(
            &cfg, &provider, &linux_provider, &acquired
        ) == AMBIT_PROCESS_METADATA_PROVIDER);
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (strcmp(argv[1], "valid") == 0) return valid();
    if (strcmp(argv[1], "failures") == 0) return failures();
    return 3;
}
"""


@pytest.fixture(scope="module")
def linux_metadata_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_linux_metadata")
    source = build_dir / "linux_metadata_contract.c"
    executable = build_dir / "linux_metadata_contract"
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
            str(SENSOR_DIR / "linux_metadata_v01.c"),
            str(SENSOR_DIR / "metadata_v01.c"),
            str(SENSOR_DIR / "control_jsonl_v01.c"),
            str(SENSOR_DIR / "json_writer_v01.c"),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
    return executable


def test_linux_provider_builds_context_from_exact_trusted_sources(
    linux_metadata_harness: Path,
) -> None:
    subprocess.run([str(linux_metadata_harness), "valid"], check=True)


def test_linux_provider_propagates_every_operation_failure(
    linux_metadata_harness: Path,
) -> None:
    subprocess.run([str(linux_metadata_harness), "failures"], check=True)
