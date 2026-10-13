from __future__ import annotations

import subprocess
import os
import select
import signal
from pathlib import Path


ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "ambit" / "sensors" / "network"


def test_lifecycle_failure_and_subject_fixtures_compile_strictly(tmp_path: Path) -> None:
    subject = SOURCE / "network_channel_lifecycle_subject_v01.c"
    subprocess.run(
        (
            "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
            "-o", str(tmp_path / "subject"), str(subject),
        ),
        check=True,
    )
    fault = SOURCE / "network_channel_lifecycle_fault_v01.c"
    binaries = {}
    for mode in range(1, 5):
        binary = tmp_path / f"fault-{mode}"
        subprocess.run(
            (
                "cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                f"-DAMBIT_NETWORK_CHANNEL_FAULT_MODE={mode}",
                "-o", str(binary), str(fault),
            ),
            check=True,
        )
        binaries[mode] = binary

    for mode, expected_ready, expected_status in (
        (1, False, 73),
        (2, False, 0),
        (3, True, None),
        (4, True, 73),
    ):
        read_fd, write_fd = os.pipe()
        previous_mask = None
        if mode == 2:
            previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM})
        try:
            process = subprocess.Popen(
                (
                    str(binaries[mode]),
                    "/unused.bpf.o",
                    "42",
                    "/tmp/unused.raw",
                    "/tmp/unused-terminal.json",
                    str(write_fd),
                ),
                pass_fds=(write_fd,),
            )
        finally:
            if previous_mask is not None:
                signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
        os.close(write_fd)
        ready, _, _ = select.select(
            (read_fd,), (), (), 1.0 if expected_ready else 0.1
        )
        token = os.read(read_fd, 1) if ready else b""
        os.close(read_fd)
        assert (token == b"1") is expected_ready
        if mode != 1:
            process.send_signal(signal.SIGTERM)
        if mode == 3:
            try:
                process.wait(timeout=0.1)
            except subprocess.TimeoutExpired:
                pass
            else:
                raise AssertionError("shutdown-timeout fixture honored SIGTERM")
            process.kill()
            process.wait()
        else:
            assert process.wait(timeout=1) == expected_status
