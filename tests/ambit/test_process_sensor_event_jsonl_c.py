"""Cross-language tests for C serialization of validated lifecycle events."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.ambit.schemas.process_sensor_records import (
    ExecEvent,
    ExitEvent,
    ForkEvent,
    ProcessEventCommon,
    ProcessEventKind,
    ProcessLifecycleEvent,
)
from src.ambit.storage.jsonl_process_sensor_records import (
    encode_process_sensor_record,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
SENSOR_ID = "process-sensor:test"
ESCAPED_SENSOR_ID = 'sensor:"\\\n雪'


HARNESS = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "decoder_v01.h"
#include "event_jsonl_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static void init_common(struct ambit_process_decoded_event_v01 *event)
{
    memset(event, 0, sizeof(*event));
    event->common.boot_ns = 18446744073709551610ULL;
    event->common.cgroup_id = 18446744073709551611ULL;
    event->common.cpu = 4294967290U;
    event->common.pid = 4294967291U;
    event->common.tgid = 4294967292U;
    event->common.uid = 4294967293U;
    event->common.gid = 4294967294U;
    event->common.comm_len = 4U;
    event->common.comm[0] = 'w';
    event->common.comm[1] = 0x00U;
    event->common.comm[2] = 0xffU;
    event->common.comm[3] = 'r';
}

static void init_fork(struct ambit_process_decoded_event_v01 *event)
{
    init_common(event);
    event->record_type = AMBIT_PROCESS_RECORD_FORK;
    event->event.fork.parent_pid = 1200U;
    event->event.fork.child_pid = 1260U;
    event->event.fork.parent_comm_len = 3U;
    event->event.fork.child_comm_len = 4U;
    memcpy(event->event.fork.parent_comm, "par", 3U);
    event->event.fork.child_comm[0] = 'c';
    event->event.fork.child_comm[1] = 0x00U;
    event->event.fork.child_comm[2] = 0xfeU;
    event->event.fork.child_comm[3] = 'd';
}

static void init_exec(struct ambit_process_decoded_event_v01 *event)
{
    init_common(event);
    event->record_type = AMBIT_PROCESS_RECORD_EXEC;
    event->event.exec.pid = 1260U;
    event->event.exec.old_pid = 1261U;
    event->event.exec.filename_len = 5U;
    event->event.exec.filename_truncated = 0U;
    event->event.exec.filename[0] = '/';
    event->event.exec.filename[1] = 'x';
    event->event.exec.filename[2] = 0x00U;
    event->event.exec.filename[3] = 0xffU;
    event->event.exec.filename[4] = 'y';
}

static void init_exit(struct ambit_process_decoded_event_v01 *event)
{
    init_common(event);
    event->record_type = AMBIT_PROCESS_RECORD_EXIT;
    event->event.exit.pid = 1260U;
    event->event.exit.priority = -20;
    event->event.exit.comm_len = 4U;
    event->event.exit.comm[0] = 'e';
    event->event.exit.comm[1] = 0x00U;
    event->event.exit.comm[2] = 0xfdU;
    event->event.exit.comm[3] = 't';
}

static int emit(const char *kind, const char *sensor_id)
{
    char output[4096];
    size_t output_length = 0U;
    enum ambit_process_event_jsonl_status_v01 status;
    struct ambit_process_decoded_event_v01 event;

    if (strcmp(kind, "fork") == 0) init_fork(&event);
    else if (strcmp(kind, "exec") == 0) init_exec(&event);
    else if (strcmp(kind, "exit") == 0) init_exit(&event);
    else return 2;
    status = ambit_process_event_jsonl_v01(
        &event,
        sensor_id,
        18446744073709551612ULL,
        output,
        sizeof(output),
        &output_length
    );
    CHECK(status == AMBIT_PROCESS_EVENT_JSONL_OK);
    CHECK(output_length > 0U);
    CHECK(output[output_length] == '\0');
    CHECK(fwrite(output, 1U, output_length, stdout) == output_length);
    return 0;
}

static int errors(void)
{
    char output[8];
    size_t required = 0U;
    enum ambit_process_event_jsonl_status_v01 status;
    struct ambit_process_decoded_event_v01 event;
    init_exit(&event);

    memset(output, 0xa5, sizeof(output));
    status = ambit_process_event_jsonl_v01(
        &event, "process-sensor:test", 1U, output, sizeof(output), &required
    );
    CHECK(status == AMBIT_PROCESS_EVENT_JSONL_BUFFER_TOO_SMALL);
    CHECK(required > sizeof(output));
    CHECK(output[0] == '\0');

    CHECK(ambit_process_event_jsonl_v01(NULL, "x", 1U, output, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT);
    CHECK(ambit_process_event_jsonl_v01(&event, NULL, 1U, output, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT);
    CHECK(ambit_process_event_jsonl_v01(&event, "x", 1U, NULL, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT);
    CHECK(ambit_process_event_jsonl_v01(&event, "x", 1U, output, sizeof(output), NULL) == AMBIT_PROCESS_EVENT_JSONL_NULL_ARGUMENT);
    CHECK(ambit_process_event_jsonl_v01(&event, "", 1U, output, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_SENSOR_ID);
    CHECK(ambit_process_event_jsonl_v01(&event, "x", 0U, output, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_SEQUENCE);
    event.record_type = 99U;
    CHECK(ambit_process_event_jsonl_v01(&event, "x", 1U, output, sizeof(output), &required) == AMBIT_PROCESS_EVENT_JSONL_RECORD_TYPE);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (strcmp(argv[1], "errors") == 0) return errors();
    if (strcmp(argv[1], "escaped") == 0)
        return emit("exec", "sensor:\"\\\n\xe9\x9b\xaa");
    return emit(argv[1], "process-sensor:test");
}
"""


def common(sensor_id: str = SENSOR_ID) -> ProcessEventCommon:
    return ProcessEventCommon(
        sensor_instance_id=sensor_id,
        sequence=18_446_744_073_709_551_612,
        boot_ns=18_446_744_073_709_551_610,
        cpu=4_294_967_290,
        cgroup_id=18_446_744_073_709_551_611,
        pid=4_294_967_291,
        tgid=4_294_967_292,
        uid=4_294_967_293,
        gid=4_294_967_294,
        comm=b"w\x00\xffr",
    )


def expected(case: str) -> bytes:
    sensor_id = ESCAPED_SENSOR_ID if case == "escaped" else SENSOR_ID
    if case == "fork":
        event_kind = ProcessEventKind.FORK
        payload = ForkEvent(1200, 1260, b"par", b"c\x00\xfed")
    elif case in ("exec", "escaped"):
        event_kind = ProcessEventKind.EXEC
        payload = ExecEvent(1260, 1261, b"/x\x00\xffy", False)
    else:
        event_kind = ProcessEventKind.EXIT
        payload = ExitEvent(1260, b"e\x00\xfdt", -20)
    return encode_process_sensor_record(
        ProcessLifecycleEvent(common(sensor_id), event_kind, payload)
    )


@pytest.fixture(scope="module")
def serializer_harness(tmp_path_factory: pytest.TempPathFactory) -> Path:
    build_dir = tmp_path_factory.mktemp("process_event_jsonl")
    source = build_dir / "event_jsonl_contract.c"
    executable = build_dir / "event_jsonl_contract"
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


@pytest.mark.parametrize("case", ["fork", "exec", "exit", "escaped"])
def test_c_event_jsonl_matches_python_reference_exactly(
    serializer_harness: Path, case: str
) -> None:
    completed = subprocess.run(
        [str(serializer_harness), case], check=True, capture_output=True
    )

    assert completed.stdout == expected(case)


def test_c_event_jsonl_rejects_invalid_calls_and_reports_required_size(
    serializer_harness: Path,
) -> None:
    subprocess.run([str(serializer_harness), "errors"], check=True)
