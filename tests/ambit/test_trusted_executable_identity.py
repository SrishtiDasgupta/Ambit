from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.trusted_executable_identity import (
    TRUSTED_EXECUTABLE_IDENTITY_SCHEMA_V01,
    TrustedExecutableIdentityObservation,
)
from src.ambit.storage.json_trusted_executable_identity import (
    decode_trusted_executable_identity_observations,
    encode_trusted_executable_identity_observations,
)
from src.ambit.trusted_executable_identity import (
    TrustedExecutableIdentityBindingError,
    bind_trusted_executable_identities,
)
from tests.ambit.test_production_operation_normalizer import process_stream, projection


def observation() -> TrustedExecutableIdentityObservation:
    projected = projection()
    execution = projected.exec_observations[0]
    return TrustedExecutableIdentityObservation(
        run_id=projected.run_id,
        source_host="white-lion-node3",
        boot_id=projected.boot_id,
        sensor_instance_id=(
            "process-sensor:22222222-2222-4222-8222-222222222222:1"
        ),
        source_sequence=4,
        exec_pid=execution.resulting_pid,
        process_start_ticks=None,
        process_fork_sequence=3,
        observed_filename=b"/bin/worker",
        mount_namespace_inode=8123,
        mount_id=41,
        device_major=8,
        device_minor=1,
        inode=9001,
        inode_generation=7,
        file_size=4096,
        ctime_ns=123456789,
        executable_sha256="a" * 64,
        trust_domain="trusted-host-executable-registry",
        measurement_method="trusted-open-file-handle-sha256",
        schema_version=TRUSTED_EXECUTABLE_IDENTITY_SCHEMA_V01,
    )


def test_binds_exact_trusted_file_handle_identity_to_exec_sequence() -> None:
    result = bind_trusted_executable_identities(
        run_id=projection().run_id,
        process_records=process_stream(),
        process_projection=projection(),
        observations=(observation(),),
    )

    assert result == {4: "a" * 64}


def test_refuses_path_or_process_substitution() -> None:
    with pytest.raises(
        TrustedExecutableIdentityBindingError,
        match="trusted executable observation disagrees",
    ):
        bind_trusted_executable_identities(
            run_id=projection().run_id,
            process_records=process_stream(),
            process_projection=projection(),
            observations=(replace(observation(), observed_filename=b"/bin/other"),),
        )


def test_trusted_executable_observation_has_exact_canonical_round_trip() -> None:
    payload = encode_trusted_executable_identity_observations((observation(),))

    assert decode_trusted_executable_identity_observations(payload) == (
        observation(),
    )

    with pytest.raises(ValueError, match="noncanonical"):
        decode_trusted_executable_identity_observations(payload + b"\n")

    with pytest.raises(ValueError, match="invalid"):
        decode_trusted_executable_identity_observations(b"")
