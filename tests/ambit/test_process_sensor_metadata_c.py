"""Contract tests for trusted process-sensor metadata acquisition."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import ProcessSensorContext
from src.ambit.storage.jsonl_process_sensor_records import (
    decode_process_sensor_record_line,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


HARNESS = r"""
#include <stdio.h>
#include <string.h>

#include "metadata_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

struct fake_host {
    char node_name[512];
    const char *boot_id;
    const char *sensor_binary_sha256;
    const char *kernel_release;
    const char *btf_sha256;
    const char *started_at_utc;
    const char *instance_uuid;
    ambit_u64 started_boot_ns;
    ambit_u32 collector_pid;
    ambit_u32 collector_euid;
    ambit_u64 cgroup_id;
    int snapshot_result;
    int resolve_result;
    int resolve_calls;
};

static void init_host(struct fake_host *host)
{
    memset(host, 0, sizeof(*host));
    strcpy(host->node_name, "white-lion-node3");
    host->boot_id = "292742ba-1227-4ef5-972e-12856c2032cd";
    host->sensor_binary_sha256 =
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    host->kernel_release = "5.15.0-194-generic";
    host->btf_sha256 =
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    host->started_at_utc = "2026-10-02T10:00:00.123456Z";
    host->instance_uuid = "12345678-1234-4abc-8def-1234567890ab";
    host->started_boot_ns = 123456789U;
    host->collector_pid = 2401U;
    host->collector_euid = 0U;
    host->cgroup_id = 4182U;
}

static int snapshot(
    void *opaque,
    struct ambit_process_host_snapshot_v01 *result
)
{
    struct fake_host *host = opaque;
    if (host->snapshot_result != 0)
        return host->snapshot_result;
    result->node_name = host->node_name;
    result->boot_id = host->boot_id;
    result->sensor_binary_sha256 = host->sensor_binary_sha256;
    result->kernel_release = host->kernel_release;
    result->btf_sha256 = host->btf_sha256;
    result->started_at_utc = host->started_at_utc;
    result->instance_uuid = host->instance_uuid;
    result->started_boot_ns = host->started_boot_ns;
    result->collector_pid = host->collector_pid;
    result->collector_euid = host->collector_euid;
    return 0;
}

static int resolve_cgroup(
    void *opaque,
    const char *path,
    ambit_u64 *cgroup_id
)
{
    struct fake_host *host = opaque;
    host->resolve_calls++;
    if (strcmp(path, "/system.slice/slurmstepd.scope/job_14109/step_0") != 0)
        return -1;
    if (host->resolve_result != 0)
        return host->resolve_result;
    *cgroup_id = host->cgroup_id;
    return 0;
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

static struct ambit_process_metadata_provider_v01 provider(void)
{
    const struct ambit_process_metadata_provider_v01 value = {
        .snapshot = snapshot,
        .resolve_cgroup = resolve_cgroup
    };
    return value;
}

static int valid(void)
{
    struct fake_host host;
    struct ambit_process_metadata_config_v01 cfg = config();
    struct ambit_process_metadata_provider_v01 source = provider();
    struct ambit_process_acquired_context_v01 acquired;
    init_host(&host);

    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_OK);
    CHECK(host.resolve_calls == 1);
    CHECK(strcmp(acquired.record.sensor_instance_id,
        "process-sensor:12345678-1234-4abc-8def-1234567890ab") == 0);
    CHECK(strcmp(acquired.record.cluster_name, "white-lion") == 0);
    CHECK(strcmp(acquired.record.node_name, "white-lion-node3") == 0);
    CHECK(acquired.record.collector_pid == 2401U);
    CHECK(acquired.record.collector_euid == 0U);
    CHECK(acquired.record.target_cgroup_id == 4182U);
    CHECK(acquired.record.ring_buffer_capacity_bytes == 1048576U);
    CHECK(acquired.record.drain_interval_microseconds == 10000U);
    CHECK(acquired.record.scope_match == AMBIT_PROCESS_SCOPE_EXACT);
    CHECK(acquired.record.started_boot_ns == 123456789U);

    host.node_name[0] = 'X';
    CHECK(strcmp(acquired.record.node_name, "white-lion-node3") == 0);
    return 0;
}

static int invalid(void)
{
    struct fake_host host;
    struct ambit_process_metadata_config_v01 cfg = config();
    struct ambit_process_metadata_provider_v01 source = provider();
    struct ambit_process_acquired_context_v01 acquired;
    init_host(&host);

    memset(&acquired, 0xa5, sizeof(acquired));
    CHECK(ambit_process_acquire_context_v01(
        NULL, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_NULL_ARGUMENT);
    CHECK(acquired.record.sensor_instance_id == NULL);

    host.collector_euid = 1001U;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_PRIVILEGE);
    host.collector_euid = 0U;

    cfg.ring_buffer_capacity_bytes = 12288U;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    cfg.ring_buffer_capacity_bytes = 1048576U;

    cfg.drain_interval_microseconds = 0U;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    cfg.drain_interval_microseconds = 1000001U;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    cfg.drain_interval_microseconds = 10000U;

    host.cgroup_id = 0U;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_SCOPE);
    host.cgroup_id = 4182U;

    host.instance_uuid = "not-a-uuid";
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    host.instance_uuid = "12345678-1234-4abc-8def-1234567890ab";

    host.btf_sha256 = "bad-digest";
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    host.btf_sha256 =
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

    host.started_at_utc = "2026-13-02T10:00:00.123456Z";
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_VALUE);
    host.started_at_utc = "2026-10-02T10:00:00.123456Z";

    memset(host.node_name, 'n', sizeof(host.node_name));
    host.node_name[sizeof(host.node_name) - 1U] = '\0';
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_CAPACITY);
    strcpy(host.node_name, "white-lion-node3");

    host.snapshot_result = -1;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_PROVIDER);
    host.snapshot_result = 0;
    host.resolve_result = -1;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_PROVIDER);

    source.snapshot = NULL;
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_NULL_ARGUMENT);
    return 0;
}

static int emit(void)
{
    char output[4096];
    size_t length = 0U;
    struct fake_host host;
    struct ambit_process_metadata_config_v01 cfg = config();
    struct ambit_process_metadata_provider_v01 source = provider();
    struct ambit_process_acquired_context_v01 acquired;
    init_host(&host);
    CHECK(ambit_process_acquire_context_v01(
        &cfg, &source, &host, &acquired
    ) == AMBIT_PROCESS_METADATA_OK);
    CHECK(ambit_process_context_jsonl_v01(
        &acquired.record, output, sizeof(output), &length
    ) == AMBIT_PROCESS_CONTROL_JSONL_OK);
    CHECK(fwrite(output, 1U, length, stdout) == length);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (strcmp(argv[1], "valid") == 0) return valid();
    if (strcmp(argv[1], "invalid") == 0) return invalid();
    if (strcmp(argv[1], "emit") == 0) return emit();
    return 3;
}
"""


@pytest.fixture(scope="module")
def metadata_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_metadata")
    source = build_dir / "metadata_contract.c"
    executable = build_dir / "metadata_contract"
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


def test_metadata_acquisition_separates_config_and_host_observations(
    metadata_harness: Path,
) -> None:
    subprocess.run([str(metadata_harness), "valid"], check=True)


def test_metadata_acquisition_rejects_untrusted_or_invalid_context(
    metadata_harness: Path,
) -> None:
    subprocess.run([str(metadata_harness), "invalid"], check=True)


def test_acquired_c_context_is_readable_by_python_reference_codec(
    metadata_harness: Path,
) -> None:
    completed = subprocess.run(
        [str(metadata_harness), "emit"], check=True, capture_output=True
    )

    decoded = decode_process_sensor_record_line(completed.stdout)
    assert isinstance(decoded, ProcessSensorContext)
    assert decoded.started_at_utc.microsecond == 123_456
