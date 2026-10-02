"""Build contract for the privileged, non-attaching BPF load probe."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="requires Linux BPF toolchain"
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = REPOSITORY_ROOT / "src/ambit/sensors/process_lifecycle"
BPF_SOURCE = SENSOR_DIR / "process_lifecycle_v01.bpf.c"
LOADER_SOURCE = SENSOR_DIR / "bpf_load_v01.c"


HARNESS = r"""
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "bpf_load_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static int validate_failures(const char *object_path)
{
    struct ambit_process_bpf_load_v01 state;

    memset(&state, 0xa5, sizeof(state));
    CHECK(ambit_process_bpf_load_v01(
        NULL, 1048576U, &state
    ) == AMBIT_PROCESS_BPF_LOAD_NULL_ARGUMENT);
    CHECK(state.object == NULL);
    CHECK(ambit_process_bpf_load_v01(
        object_path, 1048576U, NULL
    ) == AMBIT_PROCESS_BPF_LOAD_NULL_ARGUMENT);
    CHECK(ambit_process_bpf_load_v01(
        object_path, 0U, &state
    ) == AMBIT_PROCESS_BPF_LOAD_CONFIGURATION);
    CHECK(ambit_process_bpf_load_v01(
        object_path, 4095U, &state
    ) == AMBIT_PROCESS_BPF_LOAD_CONFIGURATION);
    CHECK(ambit_process_bpf_load_v01(
        object_path, 12288U, &state
    ) == AMBIT_PROCESS_BPF_LOAD_CONFIGURATION);
    if (geteuid() != 0U) {
        CHECK(ambit_process_bpf_load_v01(
            object_path, 1048576U, &state
        ) == AMBIT_PROCESS_BPF_LOAD_PRIVILEGE);
        CHECK(state.object == NULL);
    }
    ambit_process_bpf_unload_v01(NULL);
    ambit_process_bpf_unload_v01(&state);
    return 0;
}

static int load_and_close(const char *object_path, const char *capacity_text)
{
    char *end = NULL;
    unsigned long capacity;
    struct ambit_process_bpf_load_v01 state;

    errno = 0;
    capacity = strtoul(capacity_text, &end, 10);
    CHECK(errno == 0);
    CHECK(end != NULL && *end == '\0');
    CHECK(capacity <= 0xffffffffUL);
    CHECK(ambit_process_bpf_load_v01(
        object_path, (ambit_u32)capacity, &state
    ) == AMBIT_PROCESS_BPF_LOAD_OK);
    CHECK(state.object != NULL);
    CHECK(state.ring_buffer_capacity_bytes == (ambit_u32)capacity);
    ambit_process_bpf_unload_v01(&state);
    CHECK(state.object == NULL);
    CHECK(state.ring_buffer_capacity_bytes == 0U);
    return 0;
}

int main(int argc, char **argv)
{
    CHECK(argc == 3);
    if (strcmp(argv[1], "validate") == 0)
        return validate_failures(argv[2]);
    return load_and_close(argv[1], argv[2]);
}
"""


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def required_path(variable: str) -> Path:
    configured = os.environ.get(variable)
    if not configured:
        pytest.skip(f"set {variable} for the White Lion BPF build")
    path = Path(configured)
    if not path.is_file():
        pytest.fail(f"{variable} is not a readable file: {path}")
    return path


def artifact_directory(tmp_path: Path) -> Path:
    configured = os.environ.get("AMBIT_BPF_ARTIFACT_DIR")
    directory = Path(configured) if configured else tmp_path
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def test_nonattaching_load_probe_builds_for_privileged_execution(
    tmp_path: Path,
) -> None:
    header = required_path("AMBIT_VMLINUX_H")
    artifacts = artifact_directory(tmp_path)
    generated_header = artifacts / "vmlinux.h"
    if generated_header.exists() or generated_header.is_symlink():
        generated_header.unlink()
    generated_header.symlink_to(header.resolve())

    bpf_object = artifacts / "process_lifecycle_v01.bpf.o"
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
    harness_source = artifacts / "bpf_load_probe.c"
    harness_source.write_text(HARNESS, encoding="utf-8")
    probe = artifacts / "bpf_load_probe"
    compile_probe = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-I",
            str(SENSOR_DIR),
            str(harness_source),
            str(LOADER_SOURCE),
            "-o",
            str(probe),
            *shlex.split(pkg_config.stdout),
        ]
    )
    assert compile_probe.returncode == 0, compile_probe.stderr
    assert bpf_object.is_file()
    assert probe.is_file()
    validated = run([str(probe), "validate", str(bpf_object)])
    assert validated.returncode == 0, validated.stderr
