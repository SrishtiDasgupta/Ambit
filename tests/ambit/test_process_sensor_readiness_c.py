from __future__ import annotations

import subprocess
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
SOURCE = SENSOR_DIR / "readiness_v01.c"
MAIN_SOURCE = SENSOR_DIR / "collector_main_v01.c"


def test_readiness_descriptor_contract(tmp_path: Path) -> None:
    harness = tmp_path / "readiness_contract.c"
    executable = tmp_path / "readiness_contract"
    harness.write_text(
        r'''
#include "readiness_v01.h"

#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>

#define CHECK(expression) do { if (!(expression)) return __LINE__; } while (0)

int main(void)
{
    char buffer[sizeof(AMBIT_PROCESS_READY_TOKEN_V01)] = {0};
    int descriptors[2];
    ssize_t received;

    CHECK(pipe(descriptors) == 0);
    CHECK(
        ambit_process_announce_ready_v01(descriptors[1])
            == AMBIT_PROCESS_READINESS_OK
    );
    received = read(descriptors[0], buffer, sizeof(buffer));
    CHECK(received == (ssize_t)strlen(AMBIT_PROCESS_READY_TOKEN_V01));
    CHECK(memcmp(buffer, AMBIT_PROCESS_READY_TOKEN_V01, (size_t)received) == 0);
    CHECK(read(descriptors[0], buffer, sizeof(buffer)) == 0);
    CHECK(close(descriptors[0]) == 0);

    CHECK(
        ambit_process_announce_ready_v01(STDERR_FILENO)
            == AMBIT_PROCESS_READINESS_INVALID_FD
    );

    CHECK(signal(SIGPIPE, SIG_IGN) != SIG_ERR);
    CHECK(pipe(descriptors) == 0);
    CHECK(close(descriptors[0]) == 0);
    CHECK(
        ambit_process_announce_ready_v01(descriptors[1])
            == AMBIT_PROCESS_READINESS_WRITE
    );
    errno = 0;
    CHECK(fcntl(descriptors[1], F_GETFD) == -1);
    CHECK(errno == EBADF);
    return 0;
}
''',
        encoding="utf-8",
    )
    compiled = subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            str(SOURCE),
            str(harness),
            "-o",
            str(executable),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert compiled.returncode == 0, compiled.stderr

    completed = subprocess.run(
        [str(executable)], check=False, capture_output=True, text=True
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == ""
    assert completed.stderr == ""


def test_collector_main_uses_only_the_dedicated_readiness_descriptor() -> None:
    source = MAIN_SOURCE.read_text(encoding="utf-8")

    assert '#include "readiness_v01.h"' in source
    assert "--ready-fd" in source
    assert "ambit_process_announce_ready_v01(options.ready_fd)" in source
    assert 'fputs("ACTIVE\\n", stdout)' not in source


def test_collector_distinguishes_incomplete_trace_from_shutdown_failure() -> None:
    source = MAIN_SOURCE.read_text(encoding="utf-8")

    assert "trace finalized incomplete status=%d" in source
    assert "shutdown failed status=%d" in source
    assert "collector.phase == AMBIT_PROCESS_COLLECTOR_FINALIZED" in source
