"""End-to-end contract tests for the durable C sensor-stream writer."""

from __future__ import annotations

import os
import select
import stat
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
    ProcessSensorContext,
    ProcessSensorHealth,
    ProcessSensorScopeMatch,
    ProcessSensorScopeType,
    ProcessSensorStatus,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    read_process_sensor_stream,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
SENSOR_ID = "process-sensor:test"


HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "stream_writer_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static struct ambit_process_context_jsonl_v01 context_record(void)
{
    const struct ambit_process_context_jsonl_v01 context = {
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
        .target_cgroup_path =
            "/system.slice/slurmstepd.scope/job_14109/step_0",
        .started_at_utc = "2026-10-02T10:00:00Z",
        .started_boot_ns = 100U
    };
    return context;
}

static struct ambit_process_health_jsonl_v01 health_record(
    enum ambit_process_health_status_v01 status,
    ambit_u64 boot_ns,
    ambit_u64 observed,
    ambit_u64 submitted,
    ambit_u64 reserve_failures,
    ambit_u64 received,
    ambit_u64 rejected,
    ambit_u64 written,
    const char *error_code
)
{
    const struct ambit_process_health_jsonl_v01 health = {
        .sensor_instance_id = "process-sensor:test",
        .status = status,
        .boot_ns = boot_ns,
        .kernel_events_observed = observed,
        .ring_events_submitted = submitted,
        .ring_reservation_failures = reserve_failures,
        .userspace_events_received = received,
        .abi_records_rejected = rejected,
        .events_written = written,
        .userspace_write_failures = 0U,
        .error_code = error_code
    };
    return health;
}

static struct ambit_process_decoded_event_v01 fork_event(void)
{
    struct ambit_process_decoded_event_v01 event;
    memset(&event, 0, sizeof(event));
    event.record_type = AMBIT_PROCESS_RECORD_FORK;
    event.common.boot_ns = 101U;
    event.common.cgroup_id = 4182U;
    event.common.cpu = 1U;
    event.common.pid = 1260U;
    event.common.tgid = 1260U;
    event.common.uid = 1001U;
    event.common.gid = 1001U;
    event.common.comm_len = 6U;
    memcpy(event.common.comm, "worker", 6U);
    event.event.fork.parent_pid = 1200U;
    event.event.fork.child_pid = 1260U;
    event.event.fork.parent_comm_len = 9U;
    event.event.fork.child_comm_len = 6U;
    memcpy(event.event.fork.parent_comm, "apptainer", 9U);
    memcpy(event.event.fork.child_comm, "worker", 6U);
    return event;
}

static struct ambit_process_decoded_event_v01 exit_event(void)
{
    struct ambit_process_decoded_event_v01 event;
    memset(&event, 0, sizeof(event));
    event.record_type = AMBIT_PROCESS_RECORD_EXIT;
    event.common.boot_ns = 103U;
    event.common.cgroup_id = 4182U;
    event.common.cpu = 0U;
    event.common.pid = 1260U;
    event.common.tgid = 1260U;
    event.common.uid = 1001U;
    event.common.gid = 1001U;
    event.common.comm_len = 6U;
    memcpy(event.common.comm, "worker", 6U);
    event.event.exit.pid = 1260U;
    event.event.exit.priority = 120;
    event.event.exit.comm_len = 6U;
    memcpy(event.event.exit.comm, "worker", 6U);
    return event;
}

static int pipe_descriptor;

static int open_writer(
    struct ambit_process_stream_writer_v01 *writer,
    const char *directory,
    const char *partial_name,
    const char *final_name
)
{
    ambit_process_stream_writer_init_v01(writer);
    if (pipe_descriptor > 2)
        return ambit_process_stream_writer_open_pipe_v01(writer, pipe_descriptor);
    return ambit_process_stream_writer_open_v01(
        writer, directory, partial_name, final_name
    );
}

static int clean(const char *directory)
{
    struct ambit_process_stream_writer_v01 writer;
    struct ambit_process_context_jsonl_v01 context = context_record();
    struct ambit_process_health_jsonl_v01 started = health_record(
        AMBIT_PROCESS_HEALTH_STARTED, 100U, 0U, 0U, 0U, 0U, 0U, 0U, NULL
    );
    struct ambit_process_health_jsonl_v01 snapshot = health_record(
        AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT,
        102U, 1U, 1U, 0U, 1U, 0U, 1U, NULL
    );
    struct ambit_process_health_jsonl_v01 stopped = health_record(
        AMBIT_PROCESS_HEALTH_STOPPED,
        104U, 2U, 2U, 0U, 2U, 0U, 2U, NULL
    );
    struct ambit_process_decoded_event_v01 fork = fork_event();
    struct ambit_process_decoded_event_v01 exiting = exit_event();

    CHECK(open_writer(&writer, directory, "clean.partial", "clean.jsonl")
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_context_v01(&writer, &context)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 1U)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_snapshot_v01(&writer, &snapshot)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &exiting, 3U)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_finish_v01(&writer, &stopped)
        == AMBIT_PROCESS_STREAM_OK);
    return 0;
}

static int failed(const char *directory)
{
    struct ambit_process_stream_writer_v01 writer;
    struct ambit_process_context_jsonl_v01 context = context_record();
    struct ambit_process_health_jsonl_v01 started = health_record(
        AMBIT_PROCESS_HEALTH_STARTED, 100U, 0U, 0U, 0U, 0U, 0U, 0U, NULL
    );
    struct ambit_process_health_jsonl_v01 terminal = health_record(
        AMBIT_PROCESS_HEALTH_FAILED,
        102U, 2U, 2U, 0U, 2U, 1U, 1U, "abi-record-rejected"
    );
    struct ambit_process_decoded_event_v01 fork = fork_event();

    CHECK(open_writer(&writer, directory, "failed.partial", "failed.jsonl")
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_context_v01(&writer, &context)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 1U)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_finish_v01(&writer, &terminal)
        == AMBIT_PROCESS_STREAM_OK);
    return 0;
}

static int abort_session(const char *directory)
{
    struct ambit_process_stream_writer_v01 writer;
    struct ambit_process_context_jsonl_v01 context = context_record();
    struct ambit_process_health_jsonl_v01 started = health_record(
        AMBIT_PROCESS_HEALTH_STARTED, 100U, 0U, 0U, 0U, 0U, 0U, 0U, NULL
    );
    struct ambit_process_decoded_event_v01 fork = fork_event();

    CHECK(open_writer(&writer, directory, "abort.partial", "abort.jsonl")
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_context_v01(&writer, &context)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 1U)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_abort_v01(&writer)
        == AMBIT_PROCESS_STREAM_OK);
    return 0;
}

static int errors(const char *directory)
{
    FILE *existing;
    struct ambit_process_stream_writer_v01 writer;
    struct ambit_process_context_jsonl_v01 context = context_record();
    struct ambit_process_health_jsonl_v01 started = health_record(
        AMBIT_PROCESS_HEALTH_STARTED, 100U, 0U, 0U, 0U, 0U, 0U, 0U, NULL
    );
    struct ambit_process_health_jsonl_v01 snapshot = health_record(
        AMBIT_PROCESS_HEALTH_COUNTER_SNAPSHOT,
        102U, 1U, 1U, 0U, 1U, 0U, 1U, NULL
    );
    struct ambit_process_decoded_event_v01 fork = fork_event();
    struct ambit_process_decoded_event_v01 too_early = fork_event();

    CHECK(open_writer(&writer, directory, "order.partial", "order.jsonl")
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 1U)
        == AMBIT_PROCESS_STREAM_STATE);
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_STATE);
    CHECK(ambit_process_stream_writer_context_v01(&writer, &context)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 1U)
        == AMBIT_PROCESS_STREAM_STATE);
    started.sensor_instance_id = NULL;
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_IDENTITY);
    started.sensor_instance_id = "process-sensor:test";
    CHECK(ambit_process_stream_writer_started_v01(&writer, &started)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 2U)
        == AMBIT_PROCESS_STREAM_OK);
    CHECK(ambit_process_stream_writer_event_v01(&writer, &fork, 2U)
        == AMBIT_PROCESS_STREAM_SEQUENCE);
    too_early.common.boot_ns = 99U;
    CHECK(ambit_process_stream_writer_event_v01(&writer, &too_early, 3U)
        == AMBIT_PROCESS_STREAM_TIME);
    snapshot.events_written = 0U;
    CHECK(ambit_process_stream_writer_snapshot_v01(&writer, &snapshot)
        == AMBIT_PROCESS_STREAM_COUNTERS);
    CHECK(ambit_process_stream_writer_abort_v01(&writer)
        == AMBIT_PROCESS_STREAM_OK);

    existing = fopen("existing.jsonl", "wb");
    CHECK(existing != NULL);
    CHECK(fwrite("original", 1U, 8U, existing) == 8U);
    CHECK(fclose(existing) == 0);
    CHECK(open_writer(
        &writer, directory, "existing.partial", "existing.jsonl"
    ) == AMBIT_PROCESS_STREAM_ALREADY_EXISTS);
    existing = fopen("occupied.partial", "wb");
    CHECK(existing != NULL);
    CHECK(fwrite("partial", 1U, 7U, existing) == 7U);
    CHECK(fclose(existing) == 0);
    CHECK(open_writer(
        &writer, directory, "occupied.partial", "unused.jsonl"
    ) == AMBIT_PROCESS_STREAM_ALREADY_EXISTS);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 4 && strcmp(argv[1], "pipe") == 0) {
        pipe_descriptor = atoi(argv[3]);
        return clean(argv[2]);
    }
    if (argc != 3) return 2;
    if (strcmp(argv[1], "clean") == 0) return clean(argv[2]);
    if (strcmp(argv[1], "failed") == 0) return failed(argv[2]);
    if (strcmp(argv[1], "abort") == 0) return abort_session(argv[2]);
    if (strcmp(argv[1], "errors") == 0) return errors(argv[2]);
    return 3;
}
"""


def context() -> ProcessSensorContext:
    return ProcessSensorContext(
        sensor_instance_id=SENSOR_ID,
        cluster_name="white-lion",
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
        scope_match=ProcessSensorScopeMatch.EXACT,
        ring_buffer_capacity_bytes=1 << 20,
        drain_interval_microseconds=10_000,
        target_cgroup_id=4_182,
        target_cgroup_path="/system.slice/slurmstepd.scope/job_14109/step_0",
        started_at_utc=datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc),
        started_boot_ns=100,
    )


def health(
    status: ProcessSensorStatus,
    *,
    boot_ns: int,
    observed: int,
    submitted: int,
    received: int,
    rejected: int,
    written: int,
    error_code: str | None = None,
) -> ProcessSensorHealth:
    return ProcessSensorHealth(
        sensor_instance_id=SENSOR_ID,
        status=status,
        boot_ns=boot_ns,
        kernel_events_observed=observed,
        ring_events_submitted=submitted,
        ring_reservation_failures=0,
        userspace_events_received=received,
        abi_records_rejected=rejected,
        events_written=written,
        userspace_write_failures=0,
        error_code=error_code,
    )


def common(sequence: int, boot_ns: int) -> ProcessEventCommon:
    return ProcessEventCommon(
        sensor_instance_id=SENSOR_ID,
        sequence=sequence,
        boot_ns=boot_ns,
        cpu=1 if sequence == 1 else 0,
        cgroup_id=4182,
        pid=1260,
        tgid=1260,
        uid=1001,
        gid=1001,
        comm=b"worker",
    )


def fork() -> ProcessLifecycleEvent:
    return ProcessLifecycleEvent(
        common(1, 101),
        ProcessEventKind.FORK,
        ForkEvent(1200, 1260, b"apptainer", b"worker"),
    )


def exiting() -> ProcessLifecycleEvent:
    return ProcessLifecycleEvent(
        common(3, 103),
        ProcessEventKind.EXIT,
        ExitEvent(1260, b"worker", 120),
    )


@pytest.fixture(scope="module")
def writer_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_stream_writer")
    source = build_dir / "stream_writer_contract.c"
    executable = build_dir / "stream_writer_contract"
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


def run_case(writer_harness: Path, case: str, directory: Path) -> None:
    subprocess.run(
        [str(writer_harness), case, str(directory)],
        cwd=directory,
        check=True,
    )


def test_pipe_mode_preserves_exact_serialized_context_events_health_and_terminal(
    writer_harness: Path, tmp_path: Path
) -> None:
    run_case(writer_harness, 'clean', tmp_path)
    expected = (tmp_path / 'clean.jsonl').read_bytes()
    isolated = tmp_path / 'pipe-only'
    isolated.mkdir()
    read_fd, write_fd = os.pipe()
    child = subprocess.Popen([str(writer_harness), 'pipe', str(isolated), str(write_fd)],
        pass_fds=(write_fd,))
    os.close(write_fd)
    try:
        actual = bytearray()
        deadline = time.monotonic() + 5
        while True:
            ready, _, _ = select.select([read_fd], [], [], max(0, deadline - time.monotonic()))
            assert ready, 'native writer did not close its pipe within the fixture bound'
            block = os.read(read_fd, 65536)
            if not block:
                break
            actual.extend(block)
        assert child.wait(timeout=5) == 0
        assert actual == expected
        assert list(isolated.iterdir()) == []
    finally:
        os.close(read_fd)
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)


def test_clean_stream_is_atomically_published_without_partial_file(
    writer_harness: Path, tmp_path: Path
) -> None:
    run_case(writer_harness, "clean", tmp_path)
    final = tmp_path / "clean.jsonl"

    assert final.exists()
    assert not (tmp_path / "clean.partial").exists()
    assert stat.S_IMODE(final.stat().st_mode) == 0o600
    assert read_process_sensor_stream(final) == (
        context(),
        health(
            ProcessSensorStatus.STARTED,
            boot_ns=100,
            observed=0,
            submitted=0,
            received=0,
            rejected=0,
            written=0,
        ),
        fork(),
        health(
            ProcessSensorStatus.COUNTER_SNAPSHOT,
            boot_ns=102,
            observed=1,
            submitted=1,
            received=1,
            rejected=0,
            written=1,
        ),
        exiting(),
        health(
            ProcessSensorStatus.STOPPED,
            boot_ns=104,
            observed=2,
            submitted=2,
            received=2,
            rejected=0,
            written=2,
        ),
    )


def test_failed_terminal_stream_is_sealed_as_failed_evidence(
    writer_harness: Path, tmp_path: Path
) -> None:
    run_case(writer_harness, "failed", tmp_path)
    records = read_process_sensor_stream(tmp_path / "failed.jsonl")

    assert records[-1] == health(
        ProcessSensorStatus.FAILED,
        boot_ns=102,
        observed=2,
        submitted=2,
        received=2,
        rejected=1,
        written=1,
        error_code="abi-record-rejected",
    )
    assert not (tmp_path / "failed.partial").exists()


def test_abort_preserves_partial_incomplete_evidence(
    writer_harness: Path, tmp_path: Path
) -> None:
    run_case(writer_harness, "abort", tmp_path)
    partial = tmp_path / "abort.partial"

    assert partial.exists()
    assert not (tmp_path / "abort.jsonl").exists()
    records = read_process_sensor_stream(partial, require_terminal=False)
    assert records == (
        context(),
        health(
            ProcessSensorStatus.STARTED,
            boot_ns=100,
            observed=0,
            submitted=0,
            received=0,
            rejected=0,
            written=0,
        ),
        fork(),
    )


def test_writer_rejects_invalid_state_sequence_and_counter_claims(
    writer_harness: Path, tmp_path: Path
) -> None:
    run_case(writer_harness, "errors", tmp_path)
    assert (tmp_path / "order.partial").exists()
    assert (tmp_path / "existing.jsonl").read_bytes() == b"original"
    assert not (tmp_path / "existing.partial").exists()
    assert (tmp_path / "occupied.partial").read_bytes() == b"partial"
    assert not (tmp_path / "unused.jsonl").exists()
