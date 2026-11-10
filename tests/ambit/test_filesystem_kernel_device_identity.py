from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


SOURCE = Path(__file__).resolve().parents[2] / "src/ambit/sensors/filesystem"


def test_producer_decodes_internal_kernel_device_numbers_without_userspace_encoding(tmp_path):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("a C compiler is required for the actual producer helper")
    source = tmp_path / "device.c"
    source.write_text('''#include <stdio.h>
#include "filesystem_device_identity_v01.h"
int main(void)
{
    const unsigned int cases[][2] = {{252U, 1U}, {0U, 49U}, {8U, 0U}, {4095U, 1048575U}};
    unsigned int index;
    for (index = 0U; index < 4U; ++index) {
        unsigned int device = (cases[index][0] << 20U) | cases[index][1];
        printf("%u:%u\\n", ambit_filesystem_device_major_v01(device), ambit_filesystem_device_minor_v01(device));
    }
    return 0;
}
''')
    executable = tmp_path / "device"
    built = subprocess.run([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                            "-I", str(SOURCE), str(source), "-o", str(executable)], capture_output=True, check=False)
    assert built.returncode == 0, built.stderr.decode()
    result = subprocess.run([str(executable)], capture_output=True, check=False)
    assert result.returncode == 0
    assert result.stdout == b"252:1\n0:49\n8:0\n4095:1048575\n"
    producer = (SOURCE / "filesystem_open_v01.bpf.c").read_text()
    assert '#include "filesystem_device_identity_v01.h"' in producer
    assert "ambit_filesystem_device_major_v01(device)" in producer
    assert "ambit_filesystem_device_minor_v01(device)" in producer
    builder = (SOURCE.parents[3] / "scripts/prepare_filesystem_sensor_v01.sh").read_text()
    assert "filesystem_device_identity_v01.h" in builder
