"""Platform contract for the real Linux/OpenSSL metadata operations."""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


PROBE = r"""
#include <string.h>

#include "linux_metadata_system_v01.h"

int main(void)
{
    struct ambit_process_linux_metadata_ops_v01 operations;
    enum ambit_process_linux_system_status_v01 status =
        ambit_process_linux_system_operations_v01(&operations);
#ifdef __linux__
    if (status != AMBIT_PROCESS_LINUX_SYSTEM_OK) return 1;
    if (operations.hostname == NULL) return 2;
    if (operations.read_text == NULL) return 3;
    if (operations.kernel_release == NULL) return 4;
    if (operations.sha256_file == NULL) return 5;
    if (operations.clock_sample == NULL) return 6;
    if (operations.random_bytes == NULL) return 7;
    if (operations.process_identity == NULL) return 8;
    if (operations.cgroup_id == NULL) return 9;
#else
    if (status != AMBIT_PROCESS_LINUX_SYSTEM_UNSUPPORTED) return 10;
#endif
    return 0;
}
"""


LINUX_HARNESS = r"""
#include <stdio.h>
#include <string.h>

#include "linux_metadata_system_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

int main(int argc, char **argv)
{
    char text[256];
    char digest[AMBIT_PROCESS_SHA256_CAPACITY];
    ambit_u8 random[16] = {0};
    ambit_u64 seconds = 0U;
    ambit_u64 cgroup = 0U;
    ambit_u32 nanoseconds = 0U;
    ambit_u32 pid = 0U;
    ambit_u32 euid = 0U;
    size_t index;
    int any_random = 0;
    struct ambit_process_linux_metadata_ops_v01 operations;

    CHECK(argc == 3);
    CHECK(ambit_process_linux_system_operations_v01(&operations)
        == AMBIT_PROCESS_LINUX_SYSTEM_OK);
    CHECK(operations.hostname(NULL, text, sizeof(text)) == 0);
    CHECK(text[0] != '\0');
    CHECK(operations.read_text(
        NULL, "/proc/sys/kernel/random/boot_id", text, sizeof(text)
    ) == 0);
    CHECK(strchr(text, '\n') != NULL);
    CHECK(operations.kernel_release(NULL, text, sizeof(text)) == 0);
    CHECK(text[0] != '\0');
    CHECK(operations.sha256_file(NULL, argv[1], digest) == 0);
    CHECK(strcmp(digest, argv[2]) == 0);
    CHECK(operations.clock_sample(
        NULL, AMBIT_PROCESS_LINUX_CLOCK_BOOTTIME, &seconds, &nanoseconds
    ) == 0);
    CHECK(nanoseconds < 1000000000U);
    CHECK(operations.clock_sample(
        NULL, AMBIT_PROCESS_LINUX_CLOCK_REALTIME, &seconds, &nanoseconds
    ) == 0);
    CHECK(operations.random_bytes(NULL, random, sizeof(random)) == 0);
    for (index = 0U; index < sizeof(random); ++index)
        any_random |= random[index] != 0U;
    CHECK(any_random);
    CHECK(operations.process_identity(NULL, &pid, &euid) == 0);
    CHECK(pid > 0U);
    CHECK(operations.cgroup_id(NULL, "/sys/fs/cgroup", &cgroup) == 0);
    CHECK(cgroup > 0U);
    return 0;
}
"""


def compile_program(
    tmp_path: Path, source_text: str, *, openssl: bool
) -> Path:
    source = tmp_path / "contract.c"
    executable = tmp_path / "contract"
    source.write_text(source_text, encoding="utf-8")
    command = [
        "cc",
        "-std=c11",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-I",
        str(SENSOR_DIR),
        str(source),
        str(SENSOR_DIR / "linux_metadata_system_v01.c"),
        "-o",
        str(executable),
    ]
    if openssl:
        command.append("-lcrypto")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    return executable


def test_system_operations_have_an_explicit_platform_boundary(tmp_path: Path) -> None:
    executable = compile_program(
        tmp_path, PROBE, openssl=sys.platform.startswith("linux")
    )
    subprocess.run([str(executable)], check=True)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux")
def test_real_linux_operations_and_openssl_work(tmp_path: Path) -> None:
    cgroup_filesystem = Path("/sys/fs/cgroup")
    if not cgroup_filesystem.is_dir():
        pytest.skip("cgroup filesystem is unavailable")
    data = tmp_path / "digest-input"
    data.write_bytes(b"ambit-linux-provider\n")
    expected = hashlib.sha256(data.read_bytes()).hexdigest()
    executable = compile_program(tmp_path, LINUX_HARNESS, openssl=True)

    environment = dict(os.environ)
    subprocess.run(
        [str(executable), str(data), expected],
        check=True,
        env=environment,
    )
