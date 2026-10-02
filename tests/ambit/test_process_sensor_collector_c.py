"""Test-first orchestration contract for the composed C process collector."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import read_process_sensor_stream
from src.ambit.storage.jsonl_process_sensor_records import (
    decode_process_sensor_record_line,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


HARNESS = r"""
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "collector_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

enum scenario {
    SCENARIO_CLEAN = 0,
    SCENARIO_START_FAILURE = 1,
    SCENARIO_POLL_FAILURE = 2,
    SCENARIO_STOP_FAILURE = 3,
    SCENARIO_DECODE_FAILURE = 4,
    SCENARIO_RING_LOSS = 5,
    SCENARIO_COUNTER_MISMATCH = 6,
    SCENARIO_STORAGE_FAILURE = 7,
    SCENARIO_DRAIN_DECODE_FAILURE = 8
};

static enum scenario selected;
static struct ambit_process_bpf_runtime_config_v01 captured;
static unsigned int runtime_start_calls;
static unsigned int runtime_stop_calls;
static unsigned int clock_calls;

static struct ambit_process_fork_record_v01 fork_record(void)
{
    struct ambit_process_fork_record_v01 record;
    memset(&record, 0, sizeof(record));
    record.header.abi_version = AMBIT_PROCESS_ABI_VERSION;
    record.header.record_type = AMBIT_PROCESS_RECORD_FORK;
    record.header.record_size = sizeof(record);
    record.header.boot_ns = 101U;
    record.header.cgroup_id = 4182U;
    record.header.cpu = 1U;
    record.header.pid = 1260U;
    record.header.tgid = 1260U;
    record.header.uid = 1001U;
    record.header.gid = 1001U;
    record.header.comm_len = 6U;
    memcpy(record.header.comm, "worker", 6U);
    record.parent_pid = 1200U;
    record.child_pid = 1260U;
    record.parent_comm_len = 9U;
    record.child_comm_len = 6U;
    memcpy(record.parent_comm, "apptainer", 9U);
    memcpy(record.child_comm, "worker", 6U);
    return record;
}

static struct ambit_process_exit_record_v01 exit_record(void)
{
    struct ambit_process_exit_record_v01 record;
    memset(&record, 0, sizeof(record));
    record.header.abi_version = AMBIT_PROCESS_ABI_VERSION;
    record.header.record_type = AMBIT_PROCESS_RECORD_EXIT;
    record.header.record_size = sizeof(record);
    record.header.boot_ns = 102U;
    record.header.cgroup_id = 4182U;
    record.header.cpu = 0U;
    record.header.pid = 1260U;
    record.header.tgid = 1260U;
    record.header.uid = 1001U;
    record.header.gid = 1001U;
    record.header.comm_len = 6U;
    memcpy(record.header.comm, "worker", 6U);
    record.pid = 1260U;
    record.priority = 120;
    record.comm_len = 6U;
    memcpy(record.comm, "worker", 6U);
    return record;
}

static int snapshot(
    void *opaque,
    struct ambit_process_host_snapshot_v01 *result
)
{
    (void)opaque;
    memset(result, 0, sizeof(*result));
    result->node_name = "white-lion-node3";
    result->boot_id = "292742ba-1227-4ef5-972e-12856c2032cd";
    result->sensor_binary_sha256 =
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    result->kernel_release = "5.15.0-194-generic";
    result->btf_sha256 =
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    result->started_at_utc = "2026-10-02T10:00:00Z";
    result->instance_uuid = "11111111-1111-4111-8111-111111111111";
    result->started_boot_ns = 100U;
    result->collector_pid = 2401U;
    result->collector_euid = 0U;
    return 0;
}

static int resolve_cgroup(void *opaque, const char *path, ambit_u64 *result)
{
    (void)opaque;
    if (strcmp(path, "/system.slice/slurmstepd.scope/job_14109/step_0") != 0)
        return -1;
    *result = 4182U;
    return 0;
}

static int boot_clock(void *opaque, ambit_u64 *result)
{
    (void)opaque;
    clock_calls++;
    *result = 200U + clock_calls;
    return 0;
}

static enum ambit_process_bpf_runtime_status_v01 fake_start(
    const struct ambit_process_bpf_runtime_config_v01 *config,
    struct ambit_process_bpf_runtime_v01 *state
)
{
    runtime_start_calls++;
    memset(state, 0, sizeof(*state));
    state->target_cgroup_fd = -1;
    state->config_map_fd = -1;
    state->counters_map_fd = -1;
    if (selected == SCENARIO_START_FAILURE)
        return AMBIT_PROCESS_BPF_RUNTIME_LOAD;
    captured = *config;
    state->phase = AMBIT_PROCESS_BPF_RUNTIME_ACTIVE;
    return AMBIT_PROCESS_BPF_RUNTIME_OK;
}

static enum ambit_process_bpf_runtime_status_v01 fake_poll(
    struct ambit_process_bpf_runtime_v01 *state,
    int timeout_milliseconds
)
{
    struct ambit_process_fork_record_v01 record = fork_record();
    int callback_status;
    (void)state;
    (void)timeout_milliseconds;

    if (selected == SCENARIO_POLL_FAILURE)
        return AMBIT_PROCESS_BPF_RUNTIME_POLL;
    if (selected == SCENARIO_DECODE_FAILURE)
        record.header.reserved[0] = 1U;
    callback_status = captured.record(
        captured.record_context, &record, sizeof(record)
    );
    return callback_status == 0
        ? AMBIT_PROCESS_BPF_RUNTIME_OK
        : AMBIT_PROCESS_BPF_RUNTIME_CALLBACK;
}

static enum ambit_process_bpf_runtime_status_v01 fake_stop(
    struct ambit_process_bpf_runtime_v01 *state,
    struct ambit_process_bpf_runtime_result_v01 *result
)
{
    runtime_stop_calls++;
    memset(result, 0, sizeof(*result));
    state->phase = AMBIT_PROCESS_BPF_RUNTIME_NEW;
    if (selected == SCENARIO_STOP_FAILURE)
        return AMBIT_PROCESS_BPF_RUNTIME_COUNTER;
    if (selected == SCENARIO_DRAIN_DECODE_FAILURE) {
        struct ambit_process_exit_record_v01 record = exit_record();
        record.header.reserved[0] = 1U;
        result->kernel.kernel_events_observed = 1U;
        result->kernel.ring_events_submitted = 1U;
        result->userspace_events_received = 1U;
        CHECK(captured.record(
            captured.record_context, &record, sizeof(record)
        ) != 0);
        return AMBIT_PROCESS_BPF_RUNTIME_CALLBACK;
    }
    if (selected == SCENARIO_CLEAN) {
        struct ambit_process_exit_record_v01 record = exit_record();
        if (captured.record(captured.record_context, &record, sizeof(record)) != 0)
            return AMBIT_PROCESS_BPF_RUNTIME_CALLBACK;
        result->kernel.kernel_events_observed = 2U;
        result->kernel.ring_events_submitted = 2U;
        result->userspace_events_received = 2U;
        return AMBIT_PROCESS_BPF_RUNTIME_OK;
    }
    if (selected == SCENARIO_POLL_FAILURE) {
        return AMBIT_PROCESS_BPF_RUNTIME_OK;
    }
    result->kernel.kernel_events_observed =
        selected == SCENARIO_RING_LOSS ? 2U : 1U;
    result->kernel.ring_events_submitted = 1U;
    result->kernel.ring_reservation_failures =
        selected == SCENARIO_RING_LOSS ? 1U : 0U;
    result->userspace_events_received =
        selected == SCENARIO_COUNTER_MISMATCH ? 2U : 1U;
    return AMBIT_PROCESS_BPF_RUNTIME_OK;
}

static const struct ambit_process_metadata_provider_v01 metadata_provider = {
    .snapshot = snapshot,
    .resolve_cgroup = resolve_cgroup
};

static const struct ambit_process_collector_runtime_ops_v01 runtime_ops = {
    .start = fake_start,
    .poll = fake_poll,
    .stop = fake_stop
};

static struct ambit_process_collector_config_v01 config_for(
    const char *directory,
    const char *partial_name,
    const char *final_name
)
{
    const struct ambit_process_collector_config_v01 config = {
        .metadata = {
            .cluster_name = "white-lion",
            .sensor_name = "ambit-process-lifecycle-sensor",
            .sensor_version = "0.1",
            .scope_type = AMBIT_PROCESS_SCOPE_CGROUP_V2,
            .scope_match = AMBIT_PROCESS_SCOPE_EXACT,
            .ring_buffer_capacity_bytes = 1048576U,
            .drain_interval_microseconds = 10000U,
            .target_cgroup_path =
                "/system.slice/slurmstepd.scope/job_14109/step_0"
        },
        .metadata_provider = &metadata_provider,
        .metadata_context = NULL,
        .bpf_object_path = "/trusted/process_lifecycle_v01.bpf.o",
        .output_directory = directory,
        .partial_name = partial_name,
        .final_name = final_name,
        .runtime_ops = &runtime_ops,
        .boot_clock = boot_clock,
        .boot_clock_context = NULL
    };
    return config;
}

static void reset(enum scenario scenario)
{
    selected = scenario;
    memset(&captured, 0, sizeof(captured));
    runtime_start_calls = 0U;
    runtime_stop_calls = 0U;
    clock_calls = 0U;
}

static int clean(const char *directory)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "clean.partial", "clean.jsonl"
    );
    reset(SCENARIO_CLEAN);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_ACTIVE);
    CHECK(captured.target_cgroup_id == 4182U);
    CHECK(captured.scope_match == AMBIT_PROCESS_BPF_SCOPE_EXACT);
    CHECK(captured.ring_buffer_capacity_bytes == 1048576U);
    CHECK(state.context.record.drain_interval_microseconds == 10000U);
    CHECK(ambit_process_collector_poll_v01(&state, 0)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_stop_v01(&state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED);
    CHECK(runtime_start_calls == 1U);
    CHECK(runtime_stop_calls == 1U);
    return 0;
}

static int handled_failure(
    const char *directory,
    enum scenario scenario,
    const char *partial_name,
    const char *final_name,
    enum ambit_process_collector_status_v01 expected
)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, partial_name, final_name
    );
    reset(scenario);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_poll_v01(&state, 0) == expected);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED);
    CHECK(runtime_stop_calls == 1U);
    return 0;
}

static int ring_loss(const char *directory)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "loss.partial", "loss.jsonl"
    );
    reset(SCENARIO_RING_LOSS);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_poll_v01(&state, 0)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_stop_v01(&state)
        == AMBIT_PROCESS_COLLECTOR_LOSS);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED);
    return 0;
}

static int drain_decode_failure(const char *directory)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "drain-decode.partial", "drain-decode.jsonl"
    );
    reset(SCENARIO_DRAIN_DECODE_FAILURE);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_stop_v01(&state)
        == AMBIT_PROCESS_COLLECTOR_DECODE);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED);
    CHECK(runtime_stop_calls == 1U);
    return 0;
}

static int aborted(const char *directory, enum scenario scenario)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "aborted.partial", "aborted.jsonl"
    );
    enum ambit_process_collector_status_v01 status;
    reset(scenario);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    if (scenario == SCENARIO_STORAGE_FAILURE) {
        CHECK(close(state.writer.data_fd) == 0);
        state.writer.data_fd = -1;
        status = ambit_process_collector_poll_v01(&state, 0);
        CHECK(status == AMBIT_PROCESS_COLLECTOR_STREAM);
    } else if (scenario == SCENARIO_COUNTER_MISMATCH) {
        CHECK(ambit_process_collector_poll_v01(&state, 0)
            == AMBIT_PROCESS_COLLECTOR_OK);
        status = ambit_process_collector_stop_v01(&state);
        CHECK(status == AMBIT_PROCESS_COLLECTOR_COUNTERS);
    } else {
        status = ambit_process_collector_stop_v01(&state);
        CHECK(status == AMBIT_PROCESS_COLLECTOR_RUNTIME_STOP);
    }
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_ABORTED);
    CHECK(runtime_stop_calls == 1U);
    return 0;
}

static int startup_failure(const char *directory)
{
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "startup.partial", "startup.jsonl"
    );
    reset(SCENARIO_START_FAILURE);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_RUNTIME_START);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_ABORTED);
    CHECK(runtime_start_calls == 1U);
    CHECK(runtime_stop_calls == 0U);
    return 0;
}

static int state_and_overwrite(const char *directory)
{
    FILE *existing;
    struct ambit_process_collector_v01 state;
    struct ambit_process_collector_config_v01 config = config_for(
        directory, "state.partial", "state.jsonl"
    );
    reset(SCENARIO_POLL_FAILURE);
    ambit_process_collector_init_v01(NULL);
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(NULL, &state)
        == AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT);
    CHECK(ambit_process_collector_start_v01(&config, NULL)
        == AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT);
    CHECK(ambit_process_collector_poll_v01(NULL, 0)
        == AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT);
    CHECK(ambit_process_collector_stop_v01(NULL)
        == AMBIT_PROCESS_COLLECTOR_NULL_ARGUMENT);
    CHECK(ambit_process_collector_poll_v01(&state, 0)
        == AMBIT_PROCESS_COLLECTOR_STATE);
    CHECK(ambit_process_collector_stop_v01(&state)
        == AMBIT_PROCESS_COLLECTOR_STATE);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_OK);
    CHECK(ambit_process_collector_poll_v01(&state, -1)
        == AMBIT_PROCESS_COLLECTOR_CONFIGURATION);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_ACTIVE);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_STATE);
    CHECK(ambit_process_collector_poll_v01(&state, 0)
        == AMBIT_PROCESS_COLLECTOR_RUNTIME_POLL);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED);

    existing = fopen("occupied.jsonl", "wb");
    CHECK(existing != NULL);
    CHECK(fwrite("original", 1U, 8U, existing) == 8U);
    CHECK(fclose(existing) == 0);
    config = config_for(directory, "occupied.partial", "occupied.jsonl");
    ambit_process_collector_init_v01(&state);
    CHECK(ambit_process_collector_start_v01(&config, &state)
        == AMBIT_PROCESS_COLLECTOR_STREAM);
    CHECK(state.phase == AMBIT_PROCESS_COLLECTOR_ABORTED);
    CHECK(runtime_start_calls == 1U);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    if (strcmp(argv[1], "clean") == 0) return clean(argv[2]);
    if (strcmp(argv[1], "decode") == 0)
        return handled_failure(
            argv[2], SCENARIO_DECODE_FAILURE,
            "decode.partial", "decode.jsonl", AMBIT_PROCESS_COLLECTOR_DECODE
        );
    if (strcmp(argv[1], "poll") == 0)
        return handled_failure(
            argv[2], SCENARIO_POLL_FAILURE,
            "poll.partial", "poll.jsonl", AMBIT_PROCESS_COLLECTOR_RUNTIME_POLL
        );
    if (strcmp(argv[1], "loss") == 0) return ring_loss(argv[2]);
    if (strcmp(argv[1], "drain-decode") == 0)
        return drain_decode_failure(argv[2]);
    if (strcmp(argv[1], "counter") == 0)
        return aborted(argv[2], SCENARIO_COUNTER_MISMATCH);
    if (strcmp(argv[1], "storage") == 0)
        return aborted(argv[2], SCENARIO_STORAGE_FAILURE);
    if (strcmp(argv[1], "stop") == 0)
        return aborted(argv[2], SCENARIO_STOP_FAILURE);
    if (strcmp(argv[1], "startup") == 0) return startup_failure(argv[2]);
    if (strcmp(argv[1], "state") == 0) return state_and_overwrite(argv[2]);
    return 3;
}
"""


@pytest.fixture(scope="module")
def collector_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_collector")
    source = build_dir / "collector_contract.c"
    executable = build_dir / "collector_contract"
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
            str(SENSOR_DIR / "collector_v01.c"),
            str(SENSOR_DIR / "metadata_v01.c"),
            str(SENSOR_DIR / "decoder_v01.c"),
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


def run_case(executable: Path, case: str, directory: Path) -> None:
    completed = subprocess.run(
        [str(executable), case, str(directory)],
        cwd=directory,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_clean_poll_and_stop_drain_publish_ordered_stream(
    collector_harness: Path, tmp_path: Path
) -> None:
    run_case(collector_harness, "clean", tmp_path)
    records = read_process_sensor_stream(tmp_path / "clean.jsonl")

    assert [type(record) for record in records] == [
        ProcessSensorContext,
        ProcessSensorHealth,
        ProcessLifecycleEvent,
        ProcessLifecycleEvent,
        ProcessSensorHealth,
    ]
    assert [records[2].common.sequence, records[3].common.sequence] == [1, 2]
    assert records[1].status is ProcessSensorStatus.STARTED
    assert records[-1].status is ProcessSensorStatus.STOPPED
    assert records[-1].kernel_events_observed == 2
    assert records[-1].events_written == 2
    assert not (tmp_path / "clean.partial").exists()


@pytest.mark.parametrize(
    ("case", "name", "status", "error_code"),
    [
        ("decode", "decode", ProcessSensorStatus.FAILED, "abi-record-rejected"),
        (
            "drain-decode",
            "drain-decode",
            ProcessSensorStatus.FAILED,
            "abi-record-rejected",
        ),
        ("poll", "poll", ProcessSensorStatus.FAILED, "bpf-runtime-poll"),
        ("loss", "loss", ProcessSensorStatus.FAILED, "ring-reservation-loss"),
    ],
)
def test_handled_collection_failures_publish_explicit_failed_terminal(
    collector_harness: Path,
    tmp_path: Path,
    case: str,
    name: str,
    status: ProcessSensorStatus,
    error_code: str,
) -> None:
    run_case(collector_harness, case, tmp_path)
    records = read_process_sensor_stream(tmp_path / f"{name}.jsonl")

    assert records[-1].status is status
    assert records[-1].error_code == error_code
    assert not (tmp_path / f"{name}.partial").exists()


@pytest.mark.parametrize("case", ["counter", "storage", "stop"])
def test_untrustworthy_failures_preserve_only_incomplete_partial(
    collector_harness: Path, tmp_path: Path, case: str
) -> None:
    run_case(collector_harness, case, tmp_path)

    partial = tmp_path / "aborted.partial"
    assert partial.exists()
    assert not (tmp_path / "aborted.jsonl").exists()
    records = read_process_sensor_stream(partial, require_terminal=False)
    assert records
    assert not (
        isinstance(records[-1], ProcessSensorHealth)
        and records[-1].status
        in {ProcessSensorStatus.STOPPED, ProcessSensorStatus.FAILED}
    )


def test_runtime_start_failure_unwinds_without_claiming_active_collection(
    collector_harness: Path, tmp_path: Path
) -> None:
    run_case(collector_harness, "startup", tmp_path)

    partial = tmp_path / "startup.partial"
    assert partial.exists()
    assert not (tmp_path / "startup.jsonl").exists()
    lines = partial.read_bytes().splitlines(keepends=True)
    assert len(lines) == 1
    assert isinstance(decode_process_sensor_record_line(lines[0]), ProcessSensorContext)


def test_state_misuse_and_overwrite_are_rejected_without_replacing_evidence(
    collector_harness: Path, tmp_path: Path
) -> None:
    run_case(collector_harness, "state", tmp_path)

    assert (tmp_path / "occupied.jsonl").read_bytes() == b"original"
    assert not (tmp_path / "occupied.partial").exists()
