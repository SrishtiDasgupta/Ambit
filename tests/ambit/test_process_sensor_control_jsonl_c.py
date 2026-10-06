"""Cross-language tests for C context and health JSONL serialization."""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
SENSOR_ID = "process-sensor:test"


HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "control_jsonl_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static int write_result(
    enum ambit_process_control_jsonl_status_v01 status,
    const char *output,
    size_t length
)
{
    CHECK(status == AMBIT_PROCESS_CONTROL_JSONL_OK);
    CHECK(length > 0U);
    CHECK(output[length] == '\0');
    CHECK(fwrite(output, 1U, length, stdout) == length);
    return 0;
}

static int context_record(void)
{
    char output[4096];
    size_t length = 0U;
    enum ambit_process_control_jsonl_status_v01 status;
    const struct ambit_process_context_jsonl_v01 context = {
        .sensor_instance_id = "process-sensor:test",
        .cluster_name = "white-\"lion\\\n雪",
        .node_name = "white-lion-node3",
        .collector_pid = 2401U,
        .collector_euid = 0U,
        .boot_id = "292742ba-1227-4ef5-972e-12856c2032cd",
        .sensor_name = "ambit-process-lifecycle-sensor",
        .sensor_version = "0.1",
        .sensor_binary_sha256 =
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        .kernel_release = "5.15.0-194-generic",
        .btf_sha256 =
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        .scope_type = AMBIT_PROCESS_SCOPE_CGROUP_V2,
        .scope_match = AMBIT_PROCESS_SCOPE_TARGET_AND_DESCENDANTS,
        .ring_buffer_capacity_bytes = 1048576U,
        .drain_interval_microseconds = 10000U,
        .target_cgroup_id = 4182U,
        .target_cgroup_path =
            "/system.slice/slurmstepd.scope/job_14109/step_0",
        .started_at_utc = "2026-10-02T10:00:00Z",
        .started_boot_ns = 18446744073709551610ULL
    };
    status = ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &length
    );
    return write_result(status, output, length);
}

static struct ambit_process_health_jsonl_v01 base_health(void)
{
    const struct ambit_process_health_jsonl_v01 health = {
        .sensor_instance_id = "process-sensor:test",
        .status = AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT,
        .boot_ns = 18446744073709551610ULL,
        .kernel_events_observed = 12U,
        .ring_events_submitted = 11U,
        .ring_reservation_failures = 1U,
        .userspace_events_received = 11U,
        .abi_records_rejected = 0U,
        .events_written = 10U,
        .userspace_write_failures = 1U,
        .error_code = NULL
    };
    return health;
}

static int health_record(const char *kind)
{
    char output[4096];
    size_t length = 0U;
    enum ambit_process_control_jsonl_status_v01 status;
    struct ambit_process_health_jsonl_v01 health = base_health();

    if (strcmp(kind, "started") == 0) {
        health.status = AMBIT_PROCESS_HEALTH_STARTED;
        health.kernel_events_observed = 0U;
        health.ring_events_submitted = 0U;
        health.ring_reservation_failures = 0U;
        health.userspace_events_received = 0U;
        health.abi_records_rejected = 0U;
        health.events_written = 0U;
        health.userspace_write_failures = 0U;
    } else if (strcmp(kind, "stopped") == 0) {
        health.status = AMBIT_PROCESS_HEALTH_STOPPED;
        health.events_written = 11U;
        health.userspace_write_failures = 0U;
    } else if (strcmp(kind, "failed") == 0) {
        health.status = AMBIT_PROCESS_HEALTH_FAILED;
        health.abi_records_rejected = 1U;
        health.userspace_write_failures = 0U;
        health.error_code = "abi-\"record\\\n雪";
    } else if (strcmp(kind, "snapshot") != 0) {
        return 2;
    }
    status = ambit_process_health_jsonl_v01(
        &health, output, sizeof(output), &length
    );
    return write_result(status, output, length);
}

static int invalid_records(void)
{
    char output[8];
    size_t required = 0U;
    struct ambit_process_context_jsonl_v01 context = {0};
    struct ambit_process_health_jsonl_v01 health = base_health();

    memset(output, 0xa5, sizeof(output));
    CHECK(ambit_process_health_jsonl_v01(
        &health, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_BUFFER_TOO_SMALL);
    CHECK(required > sizeof(output));
    CHECK(output[0] == '\0');

    CHECK(ambit_process_context_jsonl_v01(
        NULL, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_NULL_ARGUMENT);
    CHECK(ambit_process_health_jsonl_v01(
        NULL, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_NULL_ARGUMENT);

    context.sensor_instance_id = "";
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);

    context = (struct ambit_process_context_jsonl_v01){
        .sensor_instance_id = "process-sensor:test",
        .cluster_name = "white-lion",
        .node_name = "white-lion-node3",
        .collector_pid = 2401U,
        .collector_euid = 0U,
        .boot_id = "292742ba-1227-4ef5-972e-12856c2032cd",
        .sensor_name = "ambit-process-lifecycle-sensor",
        .sensor_version = "0.1",
        .sensor_binary_sha256 =
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        .kernel_release = "5.15.0-194-generic",
        .btf_sha256 =
            "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        .scope_type = AMBIT_PROCESS_SCOPE_CGROUP_V2,
        .scope_match = AMBIT_PROCESS_SCOPE_EXACT,
        .ring_buffer_capacity_bytes = 1048576U,
        .drain_interval_microseconds = 10000U,
        .target_cgroup_id = 4182U,
        .target_cgroup_path = "/"
    };
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    context.collector_pid = 2401U;
    context.ring_buffer_capacity_bytes = 12288U;
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    context.ring_buffer_capacity_bytes = 1048576U;
    context.drain_interval_microseconds = 0U;
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    context.drain_interval_microseconds = 1000001U;
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    context.drain_interval_microseconds = 10000U;
    context.target_cgroup_path = "/system.slice/job.scope";
    context.collector_pid = 0U;
    CHECK(ambit_process_context_jsonl_v01(
        &context, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);

    health.status = AMBIT_PROCESS_HEALTH_STARTED;
    CHECK(ambit_process_health_jsonl_v01(
        &health, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    health = base_health();
    health.status = AMBIT_PROCESS_HEALTH_STOPPED;
    CHECK(ambit_process_health_jsonl_v01(
        &health, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    health = base_health();
    health.status = AMBIT_PROCESS_HEALTH_FAILED;
    CHECK(ambit_process_health_jsonl_v01(
        &health, output, sizeof(output), &required
    ) == AMBIT_PROCESS_CONTROL_JSONL_VALUE);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (strcmp(argv[1], "context") == 0) return context_record();
    if (strcmp(argv[1], "invalid") == 0) return invalid_records();
    return health_record(argv[1]);
}
"""


def expected_context() -> bytes:
    return encode_process_sensor_record(
        ProcessSensorContext(
            sensor_instance_id=SENSOR_ID,
            cluster_name='white-"lion\\\n雪',
            node_name="white-lion-node3",
            collector_pid=2_401,
            collector_euid=0,
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            sensor_name="ambit-process-lifecycle-sensor",
            sensor_version="0.1",
            sensor_binary_sha256="a" * 64,
            kernel_release="5.15.0-194-generic",
            btf_sha256="b" * 64,
            scope_type=ProcessSensorScopeType.CGROUP_V2,
            scope_match=ProcessSensorScopeMatch.TARGET_AND_DESCENDANTS,
            ring_buffer_capacity_bytes=1 << 20,
            drain_interval_microseconds=10_000,
            target_cgroup_id=4_182,
            target_cgroup_path=(
                "/system.slice/slurmstepd.scope/job_14109/step_0"
            ),
            started_at_utc=datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc),
            started_boot_ns=18_446_744_073_709_551_610,
        )
    )


def expected_health(case: str) -> bytes:
    values: dict[str, object] = {
        "sensor_instance_id": SENSOR_ID,
        "status": ProcessSensorStatus.COUNTER_SNAPSHOT,
        "boot_ns": 18_446_744_073_709_551_610,
        "kernel_events_observed": 12,
        "ring_events_submitted": 11,
        "ring_reservation_failures": 1,
        "userspace_events_received": 11,
        "abi_records_rejected": 0,
        "events_written": 10,
        "userspace_write_failures": 1,
        "error_code": None,
    }
    if case == "started":
        values.update(
            status=ProcessSensorStatus.STARTED,
            kernel_events_observed=0,
            ring_events_submitted=0,
            ring_reservation_failures=0,
            userspace_events_received=0,
            abi_records_rejected=0,
            events_written=0,
            userspace_write_failures=0,
        )
    elif case == "stopped":
        values.update(
            status=ProcessSensorStatus.STOPPED,
            events_written=11,
            userspace_write_failures=0,
        )
    elif case == "failed":
        values.update(
            status=ProcessSensorStatus.FAILED,
            abi_records_rejected=1,
            userspace_write_failures=0,
            error_code='abi-"record\\\n雪',
        )
    return encode_process_sensor_record(
        ProcessSensorHealth(**values)  # type: ignore[arg-type]
    )


@pytest.fixture(scope="module")
def control_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_control_jsonl")
    source = build_dir / "control_jsonl_contract.c"
    executable = build_dir / "control_jsonl_contract"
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


def test_c_context_jsonl_matches_python_reference_exactly(
    control_harness: Path,
) -> None:
    completed = subprocess.run(
        [str(control_harness), "context"], check=True, capture_output=True
    )
    assert completed.stdout == expected_context()


@pytest.mark.parametrize("case", ["started", "snapshot", "stopped", "failed"])
def test_c_health_jsonl_matches_python_reference_exactly(
    control_harness: Path, case: str
) -> None:
    completed = subprocess.run(
        [str(control_harness), case], check=True, capture_output=True
    )
    assert completed.stdout == expected_health(case)


def test_c_control_jsonl_rejects_invalid_records_and_reports_size(
    control_harness: Path,
) -> None:
    subprocess.run([str(control_harness), "invalid"], check=True)
