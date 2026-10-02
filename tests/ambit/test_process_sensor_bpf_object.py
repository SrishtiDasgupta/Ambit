"""Build-only contract for the process-lifecycle eBPF producer object."""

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


INSPECTOR = r"""
#include <linux/bpf.h>
#include <stdio.h>
#include <string.h>

#include <bpf/libbpf.h>

#define CHECK(condition) do { \
    if (!(condition)) { \
        fprintf(stderr, "contract check failed at line %d\n", __LINE__); \
        return __LINE__; \
    } \
} while (0)

static int check_map(
    const struct bpf_object *object,
    const char *name,
    enum bpf_map_type type,
    unsigned int key_size,
    unsigned int value_size,
    unsigned int max_entries
)
{
    struct bpf_map *map = bpf_object__find_map_by_name(object, name);

    CHECK(map != NULL);
    CHECK(bpf_map__type(map) == type);
    CHECK(bpf_map__key_size(map) == key_size);
    CHECK(bpf_map__value_size(map) == value_size);
    CHECK(bpf_map__max_entries(map) == max_entries);
    CHECK(bpf_map__pin_path(map) == NULL);
    return 0;
}

static int expected_section(const char *section)
{
    return strcmp(section, "tracepoint/sched/sched_process_fork") == 0
        || strcmp(section, "tracepoint/sched/sched_process_exec") == 0
        || strcmp(section, "tracepoint/sched/sched_process_exit") == 0;
}

int main(int argc, char **argv)
{
    struct bpf_object *object;
    struct bpf_program *program;
    struct bpf_map *map;
    unsigned int map_count = 0U;
    unsigned int program_count = 0U;

    CHECK(argc == 2);
    object = bpf_object__open_file(argv[1], NULL);
    CHECK(libbpf_get_error(object) == 0);
    CHECK(bpf_object__btf(object) != NULL);

    bpf_object__for_each_map(map, object)
        map_count++;
    CHECK(map_count == 4U);
    CHECK(check_map(
        object, "ambit_config", BPF_MAP_TYPE_ARRAY, 4U, 16U, 1U
    ) == 0);
    CHECK(check_map(
        object, "ambit_scope", BPF_MAP_TYPE_CGROUP_ARRAY, 4U, 4U, 1U
    ) == 0);
    CHECK(check_map(
        object, "ambit_counts", BPF_MAP_TYPE_PERCPU_ARRAY, 4U, 24U, 1U
    ) == 0);
    CHECK(check_map(
        object, "ambit_events", BPF_MAP_TYPE_RINGBUF, 0U, 0U, 4096U
    ) == 0);

    bpf_object__for_each_program(program, object) {
        CHECK(expected_section(bpf_program__section_name(program)));
        CHECK(bpf_program__get_type(program) == BPF_PROG_TYPE_TRACEPOINT);
        program_count++;
    }
    CHECK(program_count == 3U);
    bpf_object__close(object);
    return 0;
}
"""


def run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, check=False, capture_output=True, text=True)


def target_vmlinux_header() -> Path:
    configured = os.environ.get("AMBIT_VMLINUX_H")
    if not configured:
        pytest.skip("set AMBIT_VMLINUX_H to the target kernel's generated header")
    header = Path(configured)
    if not header.is_file():
        pytest.fail(f"AMBIT_VMLINUX_H is not a readable file: {header}")
    return header


def test_bpf_object_exposes_only_the_agreed_maps_and_tracepoints(
    tmp_path: Path,
) -> None:
    header = target_vmlinux_header()
    (tmp_path / "vmlinux.h").symlink_to(header.resolve())
    bpf_object = tmp_path / "process_lifecycle_v01.bpf.o"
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
            str(tmp_path),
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
    inspector_source = tmp_path / "inspect_bpf_object.c"
    inspector = tmp_path / "inspect_bpf_object"
    inspector_source.write_text(INSPECTOR, encoding="utf-8")
    compile_inspector = run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            str(inspector_source),
            "-o",
            str(inspector),
            *shlex.split(pkg_config.stdout),
        ]
    )
    assert compile_inspector.returncode == 0, compile_inspector.stderr
    inspected = run([str(inspector), str(bpf_object)])
    assert inspected.returncode == 0, inspected.stderr
