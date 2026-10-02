"""Ownership and validation tests for C process-sensor health assembly."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


HARNESS = r"""
#include <stdint.h>
#include <string.h>

#include "health_builder_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static struct ambit_process_stream_writer_v01 writer_with(
    enum ambit_process_stream_state_v01 state,
    ambit_u64 written,
    ambit_u64 write_failures
)
{
    struct ambit_process_stream_writer_v01 writer;
    ambit_process_stream_writer_init_v01(&writer);
    writer.state = state;
    writer.sensor_instance_id = (char *)"process-sensor:test";
    writer.events_written = written;
    writer.userspace_write_failures = write_failures;
    return writer;
}

static int valid_cases(void)
{
    struct ambit_process_health_jsonl_v01 health;
    struct ambit_process_kernel_counters_v01 kernel = {0};
    struct ambit_process_collector_counters_v01 collector = {0};
    struct ambit_process_stream_writer_v01 writer = writer_with(
        AMBIT_PROCESS_STREAM_EXPECT_STARTED, 0U, 0U
    );

    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_STARTED, 100U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_OK);
    CHECK(health.sensor_instance_id == writer.sensor_instance_id);
    CHECK(health.kernel_events_observed == 0U);
    CHECK(health.events_written == 0U);

    writer = writer_with(AMBIT_PROCESS_STREAM_ACTIVE, 1U, 0U);
    kernel.kernel_events_observed = 4U;
    kernel.ring_events_submitted = 3U;
    kernel.ring_reservation_failures = 0U;
    collector.userspace_events_received = 2U;
    collector.abi_records_rejected = 1U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT, 110U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_OK);
    CHECK(health.kernel_events_observed == 4U);
    CHECK(health.ring_events_submitted == 3U);
    CHECK(health.userspace_events_received == 2U);
    CHECK(health.abi_records_rejected == 1U);
    CHECK(health.events_written == 1U);

    writer = writer_with(AMBIT_PROCESS_STREAM_ACTIVE, 3U, 0U);
    kernel.kernel_events_observed = 3U;
    kernel.ring_events_submitted = 3U;
    kernel.ring_reservation_failures = 0U;
    collector.userspace_events_received = 3U;
    collector.abi_records_rejected = 0U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_STOPPED, 120U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_OK);

    writer = writer_with(AMBIT_PROCESS_STREAM_ACTIVE, 1U, 0U);
    kernel.kernel_events_observed = 4U;
    kernel.ring_events_submitted = 3U;
    kernel.ring_reservation_failures = 1U;
    collector.userspace_events_received = 2U;
    collector.abi_records_rejected = 1U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_FAILED, 130U,
        &kernel, &collector, "abi-record-rejected", &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_OK);
    CHECK(strcmp(health.error_code, "abi-record-rejected") == 0);
    return 0;
}

static int invalid_cases(void)
{
    struct ambit_process_health_jsonl_v01 health;
    struct ambit_process_kernel_counters_v01 kernel = {0};
    struct ambit_process_collector_counters_v01 collector = {0};
    struct ambit_process_stream_writer_v01 writer = writer_with(
        AMBIT_PROCESS_STREAM_ACTIVE, 0U, 0U
    );

    memset(&health, 0xa5, sizeof(health));
    CHECK(ambit_process_build_health_v01(
        NULL, AMBIT_PROCESS_HEALTH_STOPPED, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_NULL_ARGUMENT);
    CHECK(health.sensor_instance_id == NULL);

    writer.sensor_instance_id = NULL;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_STOPPED, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_STATE);
    writer = writer_with(AMBIT_PROCESS_STREAM_EXPECT_STARTED, 0U, 0U);
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_STOPPED, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_STATE);

    writer = writer_with(AMBIT_PROCESS_STREAM_ACTIVE, 0U, 0U);
    kernel.ring_events_submitted = 1U;
    collector.userspace_events_received = 2U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_COUNTERS);

    collector.userspace_events_received = 1U;
    collector.abi_records_rejected = UINT64_MAX;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_COUNTERS);

    collector.abi_records_rejected = 0U;
    kernel.kernel_events_observed = 2U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_FAILED, 1U,
        &kernel, &collector, "loss", &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_COUNTERS);

    kernel.kernel_events_observed = 1U;
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_FAILED, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_VALUE);

    writer = writer_with(AMBIT_PROCESS_STREAM_ACTIVE, 1U, 1U);
    CHECK(ambit_process_build_health_v01(
        &writer, AMBIT_PROCESS_HEALTH_STOPPED, 1U,
        &kernel, &collector, NULL, &health
    ) == AMBIT_PROCESS_HEALTH_BUILD_COUNTERS);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (strcmp(argv[1], "valid") == 0) return valid_cases();
    if (strcmp(argv[1], "invalid") == 0) return invalid_cases();
    return 3;
}
"""


@pytest.fixture(scope="module")
def health_builder_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_health_builder")
    source = build_dir / "health_builder_contract.c"
    executable = build_dir / "health_builder_contract"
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
            str(SENSOR_DIR / "health_builder_v01.c"),
            str(SENSOR_DIR / "stream_writer_v01.c"),
            str(SENSOR_DIR / "control_jsonl_v01.c"),
            str(SENSOR_DIR / "event_jsonl_v01.c"),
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


def test_health_builder_assembles_each_owners_counters(
    health_builder_harness: Path,
) -> None:
    subprocess.run([str(health_builder_harness), "valid"], check=True)


def test_health_builder_rejects_inconsistent_handoffs(
    health_builder_harness: Path,
) -> None:
    subprocess.run([str(health_builder_harness), "invalid"], check=True)
