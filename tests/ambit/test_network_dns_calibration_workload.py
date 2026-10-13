from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.network_dns_calibration_workload_v01 import (
    NetworkDnsCalibrationWorkloadError,
    build_query,
    validate_response,
)
from src.ambit.network_dns_calibration_linux_v01 import (
    NetworkDnsCalibrationLinuxConfiguration,
    qualification_cell,
)
from src.ambit.schemas.network_sensor_qualification import (
    NetworkQualificationEvidenceSource,
    NetworkQualificationProfile,
)


def test_workload_builds_and_validates_frozen_dns_success() -> None:
    query = build_query(0xA101, b"success.ambit.test")
    response = (
        b"\xa1\x01\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00"
        + query[12:]
        + b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04\xc0\x00\x02\x0a"
    )

    validate_response(response, 0xA101, query, 0, b"192.0.2.10")
    with pytest.raises(NetworkDnsCalibrationWorkloadError, match="disagrees"):
        validate_response(response[:-1] + b"\x0b", 0xA101, query, 0, b"192.0.2.10")


def test_executor_freezes_only_the_three_trusted_dns_profiles() -> None:
    for profile in (
        NetworkQualificationProfile.DNS_SUCCESS,
        NetworkQualificationProfile.DNS_NO_ANSWER,
        NetworkQualificationProfile.DNS_FAILURE,
    ):
        cell = qualification_cell(profile)
        assert cell.evidence_source is NetworkQualificationEvidenceSource.TRUSTED_DNS
        assert cell.cell_id == f"{profile.value}-r1"

    configuration = NetworkDnsCalibrationLinuxConfiguration(
        Path("/usr/bin/python3"), Path("/collector"), Path("/sensor.bpf.o"),
        Path("/cgroup-probe"), Path("/repository"), Path("/sys/fs/cgroup"),
        Path("/evidence"), "white-lion",
        NetworkQualificationProfile.CONNECT_IPV4_TCP_SUCCESS,
    )
    with pytest.raises(RuntimeError, match="unsupported"):
        configuration.validate()
