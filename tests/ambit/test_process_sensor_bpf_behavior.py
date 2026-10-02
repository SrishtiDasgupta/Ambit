"""Privileged behavioral calibration for the process-lifecycle BPF sensor."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="requires Linux BPF and cgroup v2"
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
BPF_SOURCE = SENSOR_DIR / "process_lifecycle_v01.bpf.c"
OPT_IN = "AMBIT_RUN_PRIVILEGED_BPF_CALIBRATION"


HARNESS = r"""
#define _GNU_SOURCE

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/magic.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

#include "bpf_runtime_v01.h"
#include "decoder_v01.h"

#define EVENT_CAPACITY 32U
#define CGROUP_HANDLE_BYTES 8U

#define CHECK(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "calibration check failed at line %d: %s\n", \
            __LINE__, #condition); \
        return -1; \
    } \
} while (0)

struct captured_events {
    struct ambit_process_decoded_event_v01 events[EVENT_CAPACITY];
    size_t count;
};

struct workload {
    pid_t launcher;
    pid_t payload;
    ambit_u64 cgroup_id;
};

static char calibration_root[PATH_MAX];
static char calibration_child[PATH_MAX];

static void cleanup_cgroups(void)
{
    if (calibration_child[0] != '\0')
        (void)rmdir(calibration_child);
    if (calibration_root[0] != '\0')
        (void)rmdir(calibration_root);
}

static int full_write(int descriptor, const void *data, size_t size)
{
    const unsigned char *cursor = data;
    size_t remaining = size;

    while (remaining > 0U) {
        const ssize_t written = write(descriptor, cursor, remaining);
        if (written < 0 && errno == EINTR)
            continue;
        if (written <= 0)
            return -1;
        cursor += (size_t)written;
        remaining -= (size_t)written;
    }
    return 0;
}

static int full_read(int descriptor, void *data, size_t size)
{
    unsigned char *cursor = data;
    size_t remaining = size;

    while (remaining > 0U) {
        const ssize_t received = read(descriptor, cursor, remaining);
        if (received < 0 && errno == EINTR)
            continue;
        if (received <= 0)
            return -1;
        cursor += (size_t)received;
        remaining -= (size_t)received;
    }
    return 0;
}

static int cgroup_id(const char *path, ambit_u64 *result)
{
    struct file_handle *handle;
    struct statfs filesystem;
    int descriptor;
    int mount_id = 0;
    int status = -1;

    descriptor = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    if (descriptor < 0 || fstatfs(descriptor, &filesystem) != 0)
        goto done;
    if ((unsigned long)filesystem.f_type != (unsigned long)CGROUP2_SUPER_MAGIC)
        goto done;
    handle = calloc(1U, sizeof(*handle) + CGROUP_HANDLE_BYTES);
    if (handle == NULL)
        goto done;
    handle->handle_bytes = CGROUP_HANDLE_BYTES;
    if (
        name_to_handle_at(descriptor, "", handle, &mount_id, AT_EMPTY_PATH) == 0
        && handle->handle_bytes == CGROUP_HANDLE_BYTES
    ) {
        memcpy(result, handle->f_handle, sizeof(*result));
        status = *result == 0U ? -1 : 0;
    }
    free(handle);
done:
    if (descriptor >= 0)
        close(descriptor);
    return status;
}

static int move_process(pid_t process, const char *cgroup_path)
{
    char path[PATH_MAX];
    char value[32];
    int descriptor;
    int length;
    int result;

    length = snprintf(path, sizeof(path), "%s/cgroup.procs", cgroup_path);
    if (length < 0 || (size_t)length >= sizeof(path))
        return -1;
    length = snprintf(value, sizeof(value), "%ld\n", (long)process);
    if (length < 0 || (size_t)length >= sizeof(value))
        return -1;
    descriptor = open(path, O_WRONLY | O_CLOEXEC);
    if (descriptor < 0)
        return -1;
    result = full_write(descriptor, value, (size_t)length);
    close(descriptor);
    return result;
}

static int run_workload(const char *cgroup_path, struct workload *result)
{
    int gate[2] = {-1, -1};
    int report[2] = {-1, -1};
    pid_t launcher = -1;
    int status;
    int outcome = -1;
    const unsigned char token = 1U;

    memset(result, 0, sizeof(*result));
    if (pipe2(gate, O_CLOEXEC) != 0 || pipe2(report, O_CLOEXEC) != 0)
        goto done;
    launcher = fork();
    if (launcher < 0)
        goto done;
    if (launcher == 0) {
        pid_t payload;
        int payload_status;
        unsigned char received;

        close(gate[1]);
        close(report[0]);
        if (full_read(gate[0], &received, sizeof(received)) != 0)
            _exit(101);
        close(gate[0]);
        payload = fork();
        if (payload < 0)
            _exit(102);
        if (payload == 0) {
            close(report[1]);
            execl("/bin/true", "ambit-calibration-payload", (char *)NULL);
            _exit(103);
        }
        if (full_write(report[1], &payload, sizeof(payload)) != 0)
            _exit(104);
        close(report[1]);
        if (waitpid(payload, &payload_status, 0) != payload)
            _exit(105);
        if (!WIFEXITED(payload_status) || WEXITSTATUS(payload_status) != 0)
            _exit(106);
        _exit(0);
    }

    close(gate[0]);
    gate[0] = -1;
    close(report[1]);
    report[1] = -1;
    result->launcher = launcher;
    if (cgroup_path != NULL && move_process(launcher, cgroup_path) != 0)
        goto done;
    if (full_write(gate[1], &token, sizeof(token)) != 0)
        goto done;
    close(gate[1]);
    gate[1] = -1;
    if (full_read(report[0], &result->payload, sizeof(result->payload)) != 0)
        goto done;
    close(report[0]);
    report[0] = -1;
    if (waitpid(launcher, &status, 0) != launcher)
        goto done;
    launcher = -1;
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0)
        goto done;
    outcome = 0;
done:
    if (gate[0] >= 0)
        close(gate[0]);
    if (gate[1] >= 0)
        close(gate[1]);
    if (report[0] >= 0)
        close(report[0]);
    if (report[1] >= 0)
        close(report[1]);
    if (launcher > 0) {
        (void)kill(launcher, SIGKILL);
        while (waitpid(launcher, &status, 0) < 0 && errno == EINTR)
            ;
    }
    return outcome;
}

static int zero_tail(
    const ambit_u8 *bytes, ambit_u8 length, size_t capacity
)
{
    size_t index;

    if ((size_t)length > capacity)
        return 0;
    for (index = (size_t)length; index < capacity; ++index) {
        if (bytes[index] != 0U)
            return 0;
    }
    return 1;
}

static void print_hex(
    const char *label, const ambit_u8 *bytes, size_t count
)
{
    size_t index;

    fprintf(stderr, "%s=", label);
    for (index = 0U; index < count; ++index)
        fprintf(stderr, "%02x", (unsigned int)bytes[index]);
    fputc('\n', stderr);
}

static int capture(void *opaque, const void *data, size_t size)
{
    struct captured_events *captured = opaque;
    struct ambit_process_event_header_v01 header;
    enum ambit_process_decode_status_v01 status;

    if (captured->count >= EVENT_CAPACITY) {
        fprintf(stderr, "capture capacity exceeded: %zu\n", captured->count);
        return -1;
    }
    status = ambit_process_decode_v01(
        data, size, &captured->events[captured->count]
    );
    if (status != AMBIT_PROCESS_DECODE_OK) {
        memset(&header, 0, sizeof(header));
        if (size >= sizeof(header))
            memcpy(&header, data, sizeof(header));
        fprintf(
            stderr,
            "decoder rejected record: status=%d size=%zu abi=%u type=%u "
            "record_size=%u comm_len=%u\n",
            (int)status,
            size,
            (unsigned int)header.abi_version,
            (unsigned int)header.record_type,
            (unsigned int)header.record_size,
            (unsigned int)header.comm_len
        );
        fprintf(
            stderr,
            "common_zero_tail=%d accepted_before_failure=%zu\n",
            zero_tail(header.comm, header.comm_len, sizeof(header.comm)),
            captured->count
        );
        print_hex("common_comm", header.comm, sizeof(header.comm));
        if (
            header.record_type == AMBIT_PROCESS_RECORD_EXIT
            && size == sizeof(struct ambit_process_exit_record_v01)
        ) {
            struct ambit_process_exit_record_v01 exit_record;

            memcpy(&exit_record, data, sizeof(exit_record));
            fprintf(
                stderr,
                "exit_comm_len=%u exit_zero_tail=%d\n",
                (unsigned int)exit_record.comm_len,
                zero_tail(
                    exit_record.comm,
                    exit_record.comm_len,
                    sizeof(exit_record.comm)
                )
            );
            print_hex(
                "exit_comm", exit_record.comm, sizeof(exit_record.comm)
            );
        }
        return -1;
    }
    captured->count++;
    return 0;
}

static int is_workload_pid(const struct workload *workload, ambit_u32 pid)
{
    return pid == (ambit_u32)workload->launcher
        || pid == (ambit_u32)workload->payload;
}

static int verify_one_workload(
    const struct captured_events *captured,
    const struct workload *workload
)
{
    size_t index;
    unsigned int forks = 0U;
    unsigned int execs = 0U;
    unsigned int payload_exits = 0U;
    unsigned int launcher_exits = 0U;

    for (index = 0U; index < captured->count; ++index) {
        const struct ambit_process_decoded_event_v01 *event =
            &captured->events[index];
        if (!is_workload_pid(workload, event->common.pid))
            continue;
        CHECK(event->common.cgroup_id == workload->cgroup_id);
        if (
            event->record_type == AMBIT_PROCESS_RECORD_FORK
            && event->event.fork.parent_pid == (ambit_u32)workload->launcher
            && event->event.fork.child_pid == (ambit_u32)workload->payload
        )
            forks++;
        else if (
            event->record_type == AMBIT_PROCESS_RECORD_EXEC
            && event->event.exec.pid == (ambit_u32)workload->payload
        )
            execs++;
        else if (
            event->record_type == AMBIT_PROCESS_RECORD_EXIT
            && event->event.exit.pid == (ambit_u32)workload->payload
        )
            payload_exits++;
        else if (
            event->record_type == AMBIT_PROCESS_RECORD_EXIT
            && event->event.exit.pid == (ambit_u32)workload->launcher
        )
            launcher_exits++;
        else
            CHECK(0);
    }
    CHECK(forks == 1U);
    CHECK(execs == 1U);
    CHECK(payload_exits == 1U);
    CHECK(launcher_exits == 1U);
    return 0;
}

static int verify_absent(
    const struct captured_events *captured,
    const struct workload *workload
)
{
    size_t index;

    for (index = 0U; index < captured->count; ++index)
        CHECK(!is_workload_pid(workload, captured->events[index].common.pid));
    return 0;
}

static int exercise_mode(
    const char *object_path,
    ambit_u32 scope_match,
    ambit_u64 root_id,
    ambit_u64 child_id
)
{
    struct captured_events captured;
    struct workload root_workload;
    struct workload child_workload;
    struct workload outside_workload;
    struct ambit_process_bpf_runtime_config_v01 config;
    struct ambit_process_bpf_runtime_v01 state;
    struct ambit_process_bpf_runtime_result_v01 result;
    enum ambit_process_bpf_runtime_status_v01 poll_status;
    const ambit_u64 expected_events =
        scope_match == AMBIT_PROCESS_BPF_SCOPE_EXACT ? 4U : 8U;

    memset(&captured, 0, sizeof(captured));
    memset(&config, 0, sizeof(config));
    config.object_path = object_path;
    config.target_cgroup_path = calibration_root;
    config.target_cgroup_id = root_id;
    config.scope_match = scope_match;
    config.ring_buffer_capacity_bytes = 1048576U;
    config.record = capture;
    config.record_context = &captured;
    CHECK(
        ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_OK
    );
    CHECK(run_workload(calibration_root, &root_workload) == 0);
    root_workload.cgroup_id = root_id;
    CHECK(run_workload(calibration_child, &child_workload) == 0);
    child_workload.cgroup_id = child_id;
    CHECK(run_workload(NULL, &outside_workload) == 0);
    poll_status = ambit_process_bpf_runtime_poll_v01(&state, 0);
    if (poll_status != AMBIT_PROCESS_BPF_RUNTIME_OK)
        fprintf(stderr, "runtime poll failed: status=%d\n", (int)poll_status);
    CHECK(poll_status == AMBIT_PROCESS_BPF_RUNTIME_OK);
    CHECK(
        ambit_process_bpf_runtime_stop_v01(&state, &result)
        == AMBIT_PROCESS_BPF_RUNTIME_OK
    );
    CHECK(captured.count == (size_t)expected_events);
    CHECK(result.kernel.kernel_events_observed == expected_events);
    CHECK(result.kernel.ring_events_submitted == expected_events);
    CHECK(result.kernel.ring_reservation_failures == 0U);
    CHECK(result.userspace_events_received == expected_events);
    CHECK(verify_one_workload(&captured, &root_workload) == 0);
    if (scope_match == AMBIT_PROCESS_BPF_SCOPE_EXACT)
        CHECK(verify_absent(&captured, &child_workload) == 0);
    else
        CHECK(verify_one_workload(&captured, &child_workload) == 0);
    CHECK(verify_absent(&captured, &outside_workload) == 0);
    return 0;
}

int main(int argc, char **argv)
{
    ambit_u64 root_id = 0U;
    ambit_u64 child_id = 0U;
    size_t root_length;
    int length;

    CHECK(argc == 2);
    CHECK(geteuid() == 0U);
    length = snprintf(
        calibration_root,
        sizeof(calibration_root),
        "/sys/fs/cgroup/ambit-calibration-%ld",
        (long)getpid()
    );
    CHECK(length > 0 && (size_t)length < sizeof(calibration_root));
    root_length = strlen(calibration_root);
    CHECK(
        root_length + sizeof("/descendant") <= sizeof(calibration_child)
    );
    memcpy(calibration_child, calibration_root, root_length);
    memcpy(
        calibration_child + root_length,
        "/descendant",
        sizeof("/descendant")
    );
    CHECK(atexit(cleanup_cgroups) == 0);
    CHECK(mkdir(calibration_root, 0700) == 0);
    CHECK(mkdir(calibration_child, 0700) == 0);
    CHECK(cgroup_id(calibration_root, &root_id) == 0);
    CHECK(cgroup_id(calibration_child, &child_id) == 0);
    CHECK(root_id != child_id);
    CHECK(
        exercise_mode(
            argv[1], AMBIT_PROCESS_BPF_SCOPE_EXACT, root_id, child_id
        ) == 0
    );
    CHECK(
        exercise_mode(
            argv[1],
            AMBIT_PROCESS_BPF_SCOPE_TARGET_AND_DESCENDANTS,
            root_id,
            child_id
        ) == 0
    );
    return 0;
}
"""


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def required_file(variable: str, *, skip_if_unset: bool = False) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        if skip_if_unset:
            pytest.skip(f"set {variable} for the White Lion calibration build")
        pytest.fail(f"set {variable} for privileged White Lion calibration")
    path = Path(configured)
    if not path.is_file():
        pytest.fail(f"{variable} is not a readable file: {path}")
    return path


def artifact_directory(tmp_path: Path) -> Path:
    configured = os.environ.get("AMBIT_BPF_ARTIFACT_DIR")
    directory = Path(configured) if configured else tmp_path
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def test_privileged_behavioral_calibration_artifacts_build(
    tmp_path: Path,
) -> None:
    header = required_file("AMBIT_VMLINUX_H", skip_if_unset=True)
    artifacts = artifact_directory(tmp_path)
    generated_header = artifacts / "vmlinux.h"
    if generated_header.exists() or generated_header.is_symlink():
        generated_header.unlink()
    generated_header.symlink_to(header.resolve())

    bpf_object = artifacts / "process_lifecycle_behavior_v01.bpf.o"
    compile_bpf = run(
        [
            "clang",
            "-g",
            "-O2",
            "-target",
            "bpf",
            "-D__TARGET_ARCH_x86",
            "-Wall",
            "-Werror",
            "-I",
            str(artifacts),
            "-I",
            str(SENSOR_DIR),
            "-c",
            str(BPF_SOURCE),
            "-o",
            str(bpf_object),
        ]
    )
    assert compile_bpf.returncode == 0, compile_bpf.stderr

    pkg_config = run(["pkg-config", "--cflags", "--libs", "libbpf"])
    assert pkg_config.returncode == 0, pkg_config.stderr
    harness_source = artifacts / "bpf_behavior_calibration.c"
    harness_source.write_text(HARNESS, encoding="utf-8")
    executable = artifacts / "bpf_behavior_calibration"
    compile_harness = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            str(harness_source),
            str(SENSOR_DIR / "bpf_runtime_v01.c"),
            str(SENSOR_DIR / "bpf_load_v01.c"),
            str(SENSOR_DIR / "decoder_v01.c"),
            "-o",
            str(executable),
            *shlex.split(pkg_config.stdout),
        ]
    )
    assert compile_harness.returncode == 0, compile_harness.stderr
    assert executable.is_file()
    assert bpf_object.is_file()


def test_exact_and_descendant_scope_capture_only_expected_processes() -> None:
    if os.environ.get(OPT_IN) != "1":
        pytest.skip(f"set {OPT_IN}=1 only for the privileged calibration run")
    assert os.geteuid() == 0, "privileged BPF calibration must run as root"

    executable = required_file("AMBIT_BPF_CALIBRATION_EXECUTABLE")
    bpf_object = required_file("AMBIT_BPF_CALIBRATION_OBJECT")
    calibrated = run([str(executable), str(bpf_object)])
    assert calibrated.returncode == 0, calibrated.stderr
