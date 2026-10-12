from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from src.ambit.storage.json_network_sensor_qualification import (
    decode_network_qualification_workload,
)


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/ambit/sensors/network/network_qualification_connect_workload_v01.c"


def test_workload_is_static_and_emits_only_the_frozen_connect_success_truth() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    assert '"connect-ipv4-tcp-success"' in source
    assert "SO_COOKIE" in source
    assert 'stat("/proc/self/ns/net"' in source
    assert "O_CREAT | O_EXCL" in source
    assert "ambit.network-sensor-qualification-workload/v0.1" in source
    assert source.count("connect(") == 1
    assert "RELEASE_FD" in source
    assert "release != 'R'" in source
    assert "getaddrinfo" not in source


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires Linux")
def test_static_workload_emits_canonical_schema_truth(tmp_path: Path) -> None:
    binary = tmp_path / "network-qualification-connect-workload-v01"
    compiled = subprocess.run(
        [
            "cc",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-pedantic",
            "-static",
            str(SOURCE),
            "-o",
            str(binary),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert compiled.returncode == 0, compiled.stderr
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    read_fd, write_fd = os.pipe()
    release_read, release_write = os.pipe()
    result_path = tmp_path / "workload.json"
    try:
        process = subprocess.Popen(
            [
                str(binary),
                "connect-ipv4-tcp-success",
                "7",
                str(server.getsockname()[1]),
                str(write_fd),
                str(release_read),
                str(result_path),
            ],
            pass_fds=(write_fd, release_read),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        os.close(write_fd)
        write_fd = -1
        os.close(release_read)
        release_read = -1
        assert os.read(read_fd, 1) == b"1"
        assert os.write(release_write, b"R") == 1
        os.close(release_write)
        release_write = -1
        accepted, _ = server.accept()
        accepted.close()
        assert process.wait(timeout=10) == 0, process.stderr.read()
    finally:
        if write_fd >= 0:
            os.close(write_fd)
        if release_read >= 0:
            os.close(release_read)
        if release_write >= 0:
            os.close(release_write)
        os.close(read_fd)
        server.close()
    workload = decode_network_qualification_workload(result_path.read_bytes())
    assert workload.profile.value == "connect-ipv4-tcp-success"
    assert workload.attempts == workload.completed == 1
    assert workload.socket_truth[0].cgroup_id == 7
    assert workload.socket_truth[0].socket_cookie > 0
