"""Build and validation contract for the attached BPF sensor runtime."""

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


HARNESS = r"""
#include <string.h>
#include <unistd.h>

#include "bpf_runtime_v01.h"

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static int accept_record(void *opaque, const void *data, size_t size)
{
    (void)opaque;
    (void)data;
    (void)size;
    return 0;
}

static struct ambit_process_bpf_runtime_config_v01 valid_config(
    const char *object_path
)
{
    const struct ambit_process_bpf_runtime_config_v01 config = {
        .object_path = object_path,
        .target_cgroup_path = "/sys/fs/cgroup/system.slice",
        .target_cgroup_id = 4182U,
        .scope_match = AMBIT_PROCESS_BPF_SCOPE_EXACT,
        .ring_buffer_capacity_bytes = 1048576U,
        .record = accept_record,
        .record_context = NULL
    };
    return config;
}

int main(int argc, char **argv)
{
    struct ambit_process_bpf_runtime_config_v01 config;
    struct ambit_process_bpf_runtime_v01 state;

    CHECK(argc == 2);
    config = valid_config(argv[1]);

    memset(&state, 0xa5, sizeof(state));
    CHECK(ambit_process_bpf_runtime_start_v01(NULL, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_NULL_ARGUMENT);
    CHECK(state.phase == AMBIT_PROCESS_BPF_RUNTIME_NEW);
    CHECK(ambit_process_bpf_runtime_start_v01(&config, NULL)
        == AMBIT_PROCESS_BPF_RUNTIME_NULL_ARGUMENT);

    config.record = NULL;
    CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION);
    config = valid_config(argv[1]);
    config.target_cgroup_id = 0U;
    CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION);
    config = valid_config(argv[1]);
    config.scope_match = 0U;
    CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION);
    config = valid_config(argv[1]);
    config.target_cgroup_path = "/";
    CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION);
    config = valid_config(argv[1]);
    config.ring_buffer_capacity_bytes = 12288U;
    CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
        == AMBIT_PROCESS_BPF_RUNTIME_CONFIGURATION);

    if (geteuid() != 0U) {
        config = valid_config(argv[1]);
        CHECK(ambit_process_bpf_runtime_start_v01(&config, &state)
            == AMBIT_PROCESS_BPF_RUNTIME_PRIVILEGE);
        CHECK(state.phase == AMBIT_PROCESS_BPF_RUNTIME_NEW);
    }
    CHECK(ambit_process_bpf_runtime_poll_v01(NULL, 0)
        == AMBIT_PROCESS_BPF_RUNTIME_NULL_ARGUMENT);
    CHECK(ambit_process_bpf_runtime_stop_v01(NULL, NULL)
        == AMBIT_PROCESS_BPF_RUNTIME_NULL_ARGUMENT);
    return 0;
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


def test_attached_runtime_contract_builds_and_rejects_invalid_startup(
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
    harness_source = artifacts / "bpf_runtime_contract.c"
    harness_source.write_text(HARNESS, encoding="utf-8")
    executable = artifacts / "bpf_runtime_contract"
    compile_runtime = run(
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
            "-o",
            str(executable),
            *shlex.split(pkg_config.stdout),
        ]
    )
    assert compile_runtime.returncode == 0, compile_runtime.stderr
    validated = run([str(executable), str(bpf_object)])
    assert validated.returncode == 0, validated.stderr
