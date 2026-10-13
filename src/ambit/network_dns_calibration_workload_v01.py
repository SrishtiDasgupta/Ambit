"""Independent deterministic DNS workload truth for v0.1 calibration."""

from __future__ import annotations

import argparse
import os
import socket
import time
from pathlib import Path

from .schemas.network_sensor_qualification import (
    NetworkQualificationDnsTruth,
    NetworkQualificationProfile,
    NetworkQualificationWorkloadResult,
)
from .schemas.network_sensor_records import (
    NetworkAddressFamily,
    NetworkOperationOutcome,
    NetworkResolvedAddress,
)
from .storage.json_network_sensor_qualification import (
    encode_network_qualification_workload,
)


_PROFILES = {
    NetworkQualificationProfile.DNS_SUCCESS: (b"success.ambit.test", 0, b"192.0.2.10"),
    NetworkQualificationProfile.DNS_NO_ANSWER: (b"empty.ambit.test", 0, None),
    NetworkQualificationProfile.DNS_FAILURE: (b"failure.ambit.test", 3, None),
}


class NetworkDnsCalibrationWorkloadError(RuntimeError):
    """Raised when deterministic DNS workload truth cannot be established."""


def _wire_name(name: bytes) -> bytes:
    labels = name.split(b".")
    if any(not label or len(label) > 63 for label in labels):
        raise NetworkDnsCalibrationWorkloadError("query name is invalid")
    return b"".join(bytes((len(label),)) + label for label in labels) + b"\0"


def build_query(transaction: int, name: bytes) -> bytes:
    """Build the frozen single-question IN/A query without sensor code."""

    return (
        transaction.to_bytes(2, "big") + b"\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
        + _wire_name(name) + b"\x00\x01\x00\x01"
    )


def validate_response(
    payload: bytes, transaction: int, query: bytes, expected_code: int, expected_answer: bytes | None
) -> None:
    """Validate exact server bytes independently from the sensor projector."""

    question = query[12:]
    answer = b"" if expected_answer is None else (
        b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04"
        + socket.inet_aton(expected_answer.decode("ascii"))
    )
    expected = (
        transaction.to_bytes(2, "big")
        + (0x8180 | expected_code).to_bytes(2, "big")
        + b"\x00\x01"
        + (1 if expected_answer is not None else 0).to_bytes(2, "big")
        + b"\x00\x00\x00\x00" + question + answer
    )
    if payload != expected:
        raise NetworkDnsCalibrationWorkloadError("DNS response disagrees with frozen truth")


def _write_once(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written < 1:
                raise NetworkDnsCalibrationWorkloadError("cannot write workload truth")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def execute(profile: NetworkQualificationProfile, cgroup_id: int, port: int, output: Path) -> None:
    name, resolver_code, answer = _PROFILES[profile]
    started = time.monotonic_ns()
    transaction = 0xA101 + tuple(_PROFILES).index(profile)
    query = build_query(transaction, name)
    client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    client.settimeout(5)
    try:
        client.sendto(query, ("127.0.0.1", port))
        response, peer = client.recvfrom(512)
        if peer != ("127.0.0.1", port):
            raise NetworkDnsCalibrationWorkloadError("DNS response peer is invalid")
        validate_response(response, transaction, query, resolver_code, answer)
    finally:
        client.close()
    netns = os.stat("/proc/self/ns/net", follow_symlinks=True).st_ino
    outcome = (
        NetworkOperationOutcome.SUCCEEDED
        if resolver_code == 0 else NetworkOperationOutcome.FAILED
    )
    answers = () if answer is None else (
        NetworkResolvedAddress(NetworkAddressFamily.IPV4, answer),
    )
    result = NetworkQualificationWorkloadResult(
        profile, 1, 1, 0, (),
        (NetworkQualificationDnsTruth(
            1, cgroup_id, netns, os.getpid(), os.getpid(), name, outcome,
            resolver_code, answers, False, False,
        ),),
        started, time.monotonic_ns(),
    )
    _write_once(output, encode_network_qualification_workload(result))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=tuple(item.value for item in _PROFILES))
    parser.add_argument("cgroup_id", type=int)
    parser.add_argument("server_port", type=int)
    parser.add_argument("ready_fd", type=int)
    parser.add_argument("release_fd", type=int)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args(argv)
    if os.write(arguments.ready_fd, b"1") != 1:
        raise NetworkDnsCalibrationWorkloadError("cannot publish readiness")
    os.close(arguments.ready_fd)
    if os.read(arguments.release_fd, 1) != b"R":
        raise NetworkDnsCalibrationWorkloadError("release token is invalid")
    os.close(arguments.release_fd)
    execute(
        NetworkQualificationProfile(arguments.profile), arguments.cgroup_id,
        arguments.server_port, arguments.output,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
