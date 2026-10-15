from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.production_workload_execution import (
    ProductionWorkloadExecutionObservation,
    ProductionWorkloadExecutionValidationError,
    ProductionWorkloadTermination,
)
from src.ambit.storage.json_production_workload_execution import (
    ProductionWorkloadExecutionAlreadyExistsError,
    ProductionWorkloadExecutionDecodeError,
    decode_production_workload_execution_observation,
    encode_production_workload_execution_observation,
    production_workload_execution_observation_sha256,
    read_production_workload_execution_observation,
    write_production_workload_execution_observation,
)


def observation() -> ProductionWorkloadExecutionObservation:
    return ProductionWorkloadExecutionObservation(
        run_id="production-lifecycle-20261015-001",
        workload_release_sha256="a" * 64,
        observed_at_utc=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        termination=ProductionWorkloadTermination.EXITED,
        exit_code=17,
        reason_code=None,
    )


def test_execution_observation_round_trips_canonically_and_writes_once(
    tmp_path,
) -> None:
    value = observation()
    payload = encode_production_workload_execution_observation(value)
    path = tmp_path / "workload-execution.json"

    write_production_workload_execution_observation(path, value)

    assert decode_production_workload_execution_observation(payload) == value
    assert read_production_workload_execution_observation(path) == value
    assert path.read_bytes() == payload
    assert path.stat().st_mode & 0o777 == 0o600
    assert production_workload_execution_observation_sha256(value) == (
        "e4c3ef8593fac05f2e100ba63aa09d33da913efcee4c367d1b00c37f8314f9e2"
    )
    with pytest.raises(ProductionWorkloadExecutionAlreadyExistsError):
        write_production_workload_execution_observation(path, value)


def test_execution_observation_keeps_timeout_distinct_from_exit() -> None:
    value = replace(
        observation(),
        termination=ProductionWorkloadTermination.TIMED_OUT,
        exit_code=None,
        reason_code="workload-timeout",
    )

    assert (
        decode_production_workload_execution_observation(
            encode_production_workload_execution_observation(value)
        )
        == value
    )


def test_execution_observation_rejects_conflicting_result_fields() -> None:
    with pytest.raises(ProductionWorkloadExecutionValidationError, match="fields"):
        replace(observation(), reason_code="exit-failed")
    with pytest.raises(ProductionWorkloadExecutionValidationError, match="fields"):
        replace(
            observation(),
            termination=ProductionWorkloadTermination.OBSERVATION_FAILED,
            exit_code=None,
            reason_code=None,
        )


def test_execution_observation_decoder_rejects_noncanonical_bytes() -> None:
    payload = encode_production_workload_execution_observation(observation())

    with pytest.raises(ProductionWorkloadExecutionDecodeError):
        decode_production_workload_execution_observation(payload + b"\n")
