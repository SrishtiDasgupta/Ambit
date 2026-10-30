from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.production_native_slurm_admission import (
    ProductionNativeSlurmAdmissionError,
    ProductionNativeSlurmAdmissionRequest,
    ProductionNativeSlurmAdmissionReceipt,
    encode_production_native_slurm_admission_request,
    request_production_native_slurm_admission,
)


HEX = "a" * 64


def request() -> ProductionNativeSlurmAdmissionRequest:
    return ProductionNativeSlurmAdmissionRequest(
        run_id="lammps-run-001",
        plan_created_at_utc="2026-10-30T12:00:00Z",
        cluster_name="white-lion",
        job_id=14154,
        step_number=0,
        attempt_ordinal=1,
        attempt_plan_sha256=HEX,
        nodes=4,
        mpi_ranks=8,
        cpus_per_task=1,
        memory_mib=4096,
        time_limit_seconds=300,
    )


class Socket:
    def __init__(self, response: bytes) -> None:
        self.response = response
        self.sent = b""
        self.timeout: float | None = None

    def settimeout(self, value: float) -> None:
        self.timeout = value

    def connect(self, address: str) -> None:
        assert address == "/run/ambit/admission/service.sock"

    def sendall(self, payload: bytes) -> None:
        self.sent += payload

    def recv(self, size: int) -> bytes:
        if not self.response:
            return b""
        chunk, self.response = self.response[:size], self.response[size:]
        return chunk

    def close(self) -> None:
        pass


def test_requests_write_once_admission_and_release_for_held_job() -> None:
    value = request()
    request_sha256 = hashlib.sha256(
        encode_production_native_slurm_admission_request(value)
    ).hexdigest()
    response = (
        json.dumps(
            {
                "schema_version": "ambit.production-native-slurm-admission-receipt/v0.1",
                "disposition": "admitted-and-released",
                "run_id": value.run_id,
                "cluster_name": value.cluster_name,
                "job_id": value.job_id,
                "step_number": value.step_number,
                "request_sha256": request_sha256,
                "admission_sha256": "b" * 64,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")
    connection = Socket(response)

    receipt = request_production_native_slurm_admission(
        socket_path=Path("/run/ambit/admission/service.sock"),
        request=value,
        timeout_seconds=15,
        socket_factory=lambda: connection,
    )

    assert isinstance(receipt, ProductionNativeSlurmAdmissionReceipt)
    assert receipt.disposition == "admitted-and-released"
    assert connection.sent == encode_production_native_slurm_admission_request(value)
    assert connection.timeout == 15


def test_rejects_receipt_for_another_concurrent_job() -> None:
    value = request()
    response = (
        json.dumps(
            {
                "schema_version": "ambit.production-native-slurm-admission-receipt/v0.1",
                "disposition": "admitted-and-released",
                "run_id": value.run_id,
                "cluster_name": value.cluster_name,
                "job_id": value.job_id + 1,
                "step_number": value.step_number,
                "request_sha256": hashlib.sha256(
                    encode_production_native_slurm_admission_request(value)
                ).hexdigest(),
                "admission_sha256": "b" * 64,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode("utf-8")

    with pytest.raises(ProductionNativeSlurmAdmissionError, match="identity"):
        request_production_native_slurm_admission(
            socket_path=Path("/run/ambit/admission/service.sock"),
            request=value,
            timeout_seconds=15,
            socket_factory=lambda: Socket(response),
        )


def test_rejects_nonintegral_topology() -> None:
    with pytest.raises(ProductionNativeSlurmAdmissionError, match="topology"):
        ProductionNativeSlurmAdmissionRequest(
            run_id="lammps-run-001",
            plan_created_at_utc="2026-10-30T12:00:00Z",
            cluster_name="white-lion",
            job_id=14154,
            step_number=0,
            attempt_ordinal=1,
            attempt_plan_sha256=HEX,
            nodes=3,
            mpi_ranks=8,
            cpus_per_task=1,
            memory_mib=4096,
            time_limit_seconds=300,
        )
