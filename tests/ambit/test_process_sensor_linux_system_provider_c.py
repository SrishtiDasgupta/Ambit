"""Integration contract for the real Linux process-sensor metadata provider."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"


PLATFORM_PROBE = r"""
#include "linux_metadata_system_provider_v01.h"

int main(void)
{
    struct ambit_process_linux_system_provider_v01 state;
    struct ambit_process_metadata_provider_v01 provider;
    enum ambit_process_linux_system_provider_status_v01 status;

    if (ambit_process_linux_system_provider_init_v01(NULL, &provider)
        != AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_NULL_ARGUMENT) return 1;
    if (ambit_process_linux_system_provider_init_v01(&state, NULL)
        != AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_NULL_ARGUMENT) return 2;
    status = ambit_process_linux_system_provider_init_v01(&state, &provider);

#ifdef __linux__
    if (status != AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_OK) return 3;
    if (provider.snapshot == NULL) return 4;
    if (provider.resolve_cgroup == NULL) return 5;
#else
    if (status != AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_UNSUPPORTED) return 6;
#endif
    return 0;
}
"""


LINUX_HARNESS = r"""
#include <ctype.h>
#include <string.h>
#include <unistd.h>

#include "linux_metadata_system_provider_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static int is_lower_hex_sha256(const char *value)
{
    size_t index;

    if (value == NULL || strlen(value) != 64U)
        return 0;
    for (index = 0U; index < 64U; ++index) {
        if (!isdigit((unsigned char)value[index])
            && !(value[index] >= 'a' && value[index] <= 'f'))
            return 0;
    }
    return 1;
}

int main(void)
{
    struct ambit_process_linux_system_provider_v01 state;
    struct ambit_process_metadata_provider_v01 provider;
    struct ambit_process_host_snapshot_v01 snapshot;
    ambit_u64 cgroup_id = 0U;

    CHECK(ambit_process_linux_system_provider_init_v01(&state, &provider)
        == AMBIT_PROCESS_LINUX_SYSTEM_PROVIDER_OK);
    CHECK(provider.snapshot != NULL);
    CHECK(provider.resolve_cgroup != NULL);
    CHECK(provider.snapshot(&state.metadata, &snapshot) == 0);
    CHECK(snapshot.node_name != NULL && snapshot.node_name[0] != '\0');
    CHECK(snapshot.boot_id != NULL && strlen(snapshot.boot_id) == 36U);
    CHECK(is_lower_hex_sha256(snapshot.sensor_binary_sha256));
    CHECK(snapshot.kernel_release != NULL && snapshot.kernel_release[0] != '\0');
    CHECK(is_lower_hex_sha256(snapshot.btf_sha256));
    CHECK(snapshot.started_at_utc != NULL
        && snapshot.started_at_utc[0] != '\0');
    CHECK(snapshot.instance_uuid != NULL
        && strlen(snapshot.instance_uuid) == 36U);
    CHECK(snapshot.instance_uuid[14] == '4');
    CHECK(snapshot.instance_uuid[19] == '8'
        || snapshot.instance_uuid[19] == '9'
        || snapshot.instance_uuid[19] == 'a'
        || snapshot.instance_uuid[19] == 'b');
    CHECK(snapshot.started_boot_ns > 0U);
    CHECK(snapshot.collector_pid == (ambit_u32)getpid());
    CHECK(snapshot.collector_euid == (ambit_u32)geteuid());
    CHECK(provider.resolve_cgroup(
        &state.metadata, "/sys/fs/cgroup", &cgroup_id
    ) == 0);
    CHECK(cgroup_id > 0U);
    return 0;
}
"""


def compile_program(tmp_path: Path, source_text: str) -> Path:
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
        str(SENSOR_DIR / "linux_metadata_system_provider_v01.c"),
        str(SENSOR_DIR / "linux_metadata_system_v01.c"),
        str(SENSOR_DIR / "linux_metadata_v01.c"),
        "-o",
        str(executable),
    ]
    if sys.platform.startswith("linux"):
        command.append("-lcrypto")
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
    return executable


def test_system_provider_has_an_explicit_platform_boundary(tmp_path: Path) -> None:
    executable = compile_program(tmp_path, PLATFORM_PROBE)
    subprocess.run([str(executable)], check=True)


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux")
def test_system_provider_acquires_real_linux_snapshot(tmp_path: Path) -> None:
    executable = compile_program(tmp_path, LINUX_HARNESS)
    subprocess.run([str(executable)], check=True)
