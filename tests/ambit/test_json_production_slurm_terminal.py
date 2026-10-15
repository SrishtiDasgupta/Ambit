from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.production_slurm_terminal import (
    ProductionSlurmTerminalHandoff,
    ProductionSlurmTerminalValidationError,
)
from src.ambit.storage.json_production_slurm_terminal import (
    decode_production_slurm_terminal_handoff,
    encode_production_slurm_terminal_handoff,
    read_production_slurm_terminal_handoff,
    write_production_slurm_terminal_handoff,
)


def handoff() -> ProductionSlurmTerminalHandoff:
    return ProductionSlurmTerminalHandoff(
        run_id="production-lifecycle-20261015-001",
        created_at_utc=datetime(2026, 10, 15, 12, 0, tzinfo=timezone.utc),
        job_id=14156,
        step_id="14156.0",
        subject_sha256="1" * 64,
        workload_release_sha256="2" * 64,
        workload_execution_sha256="3" * 64,
        slurm_precondition_sha256="4" * 64,
        compatibility_manifest_sha256="5" * 64,
    )


def test_slurm_terminal_handoff_round_trips_canonically(tmp_path) -> None:
    expected = handoff()
    payload = encode_production_slurm_terminal_handoff(expected)
    path = tmp_path / "slurm-terminal-handoff.json"

    write_production_slurm_terminal_handoff(path, expected)

    assert decode_production_slurm_terminal_handoff(payload) == expected
    assert read_production_slurm_terminal_handoff(path) == expected
    assert path.read_bytes() == payload
    assert path.stat().st_mode & 0o777 == 0o600


def test_handoff_requires_step_to_belong_to_job() -> None:
    with pytest.raises(
        ProductionSlurmTerminalValidationError,
        match="job and step identity",
    ):
        replace(handoff(), step_id="14157.0")


def test_decoder_rejects_noncanonical_or_extra_fields() -> None:
    payload = encode_production_slurm_terminal_handoff(handoff())

    with pytest.raises(ValueError):
        decode_production_slurm_terminal_handoff(payload.replace(b"{", b'{"x":1,', 1))
    with pytest.raises(ValueError, match="noncanonical"):
        decode_production_slurm_terminal_handoff(payload.replace(b'":', b'": ', 1))
