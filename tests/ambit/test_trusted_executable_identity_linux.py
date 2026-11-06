from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.trusted_executable_identity_linux import (
    TrustedExecutableIdentityLinuxError,
    TrustedExecutableKernelAttestation,
    observe_trusted_executable_handle,
)


BOOT_ID = "22222222-2222-4222-8222-222222222222"
SENSOR_ID = "process-sensor:22222222-2222-4222-8222-222222222222:1"


def _attestation(descriptor: int) -> TrustedExecutableKernelAttestation:
    value = os.fstat(descriptor)
    return TrustedExecutableKernelAttestation(
        device_major=os.major(value.st_dev),
        device_minor=os.minor(value.st_dev),
        inode=value.st_ino,
        inode_generation=0,
        file_size=value.st_size,
        ctime_ns=value.st_ctime_ns,
        mount_namespace_inode=8123,
        mount_id=41,
    )


def test_hashes_exact_open_handle_without_changing_offset(tmp_path: Path) -> None:
    executable = tmp_path / "worker"
    executable.write_bytes(b"exact executable bytes")
    descriptor = os.open(executable, os.O_RDONLY)
    try:
        os.lseek(descriptor, 5, os.SEEK_SET)
        result = observe_trusted_executable_handle(
            descriptor=descriptor,
            attestation=_attestation(descriptor),
            run_id="run-001",
            source_host="white-lion-node3",
            boot_id=BOOT_ID,
            sensor_instance_id=SENSOR_ID,
            source_sequence=4,
            exec_pid=200,
            process_start_ticks=None,
            process_fork_sequence=3,
            observed_filename=b"/opt/workload/worker",
            trust_domain="trusted-host-executable-registry",
        )

        assert result.executable_sha256 == hashlib.sha256(
            executable.read_bytes()
        ).hexdigest()
        assert os.lseek(descriptor, 0, os.SEEK_CUR) == 5
        assert result.inode == os.fstat(descriptor).st_ino
    finally:
        os.close(descriptor)


def test_refuses_handle_that_disagrees_with_kernel_attestation(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "worker"
    executable.write_bytes(b"exact executable bytes")
    descriptor = os.open(executable, os.O_RDONLY)
    try:
        with pytest.raises(
            TrustedExecutableIdentityLinuxError,
            match="kernel attestation disagree",
        ):
            observe_trusted_executable_handle(
                descriptor=descriptor,
                attestation=replace(
                    _attestation(descriptor),
                    inode=os.fstat(descriptor).st_ino + 1,
                ),
                run_id="run-001",
                source_host="white-lion-node3",
                boot_id=BOOT_ID,
                sensor_instance_id=SENSOR_ID,
                source_sequence=4,
                exec_pid=200,
                process_start_ticks=None,
                process_fork_sequence=3,
                observed_filename=b"/opt/workload/worker",
                trust_domain="trusted-host-executable-registry",
            )
    finally:
        os.close(descriptor)
