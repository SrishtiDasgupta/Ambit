from __future__ import annotations

import json
import stat

import pytest

from src.ambit.pilot_process_scope_normalizer import (
    PilotProcessScopeNormalization,
    ProcessScopeEventAttribution,
    ProcessScopeRole,
    ProcessScopeRoleCount,
)
from src.ambit.schemas.process_sensor_records import ProcessEventKind
from src.ambit.storage.json_pilot_process_scope_normalization import (
    PilotProcessScopeNormalizationDecodeError,
    decode_pilot_process_scope_normalization,
    encode_pilot_process_scope_normalization,
    read_pilot_process_scope_normalization,
    write_pilot_process_scope_normalization,
)


def result() -> PilotProcessScopeNormalization:
    events = (
        ProcessScopeEventAttribution(
            1, ProcessEventKind.EXEC, 12, 101, 101, 1000, 1000,
            ProcessScopeRole.VERIFIED_BATCH_SCOPE,
        ),
        ProcessScopeEventAttribution(
            2, ProcessEventKind.FORK, 13, 102, 102, 1000, 1000,
            ProcessScopeRole.UNRESOLVED_JOB_DESCENDANT,
        ),
    )
    counts = {role: 0 for role in ProcessScopeRole}
    for item in events:
        counts[item.scope_role] += 1
    return PilotProcessScopeNormalization(
        run_id="run-1", job_id=42, step_id="42.0", sensor_instance_id="sensor:1",
        process_stream_sha256="a" * 64,
        job_verification_sha256="b" * 64,
        step_verification_sha256="c" * 64,
        event_count=2,
        role_counts=tuple(ProcessScopeRoleCount(role, counts[role]) for role in ProcessScopeRole),
        events=events,
    )


def test_codec_is_exact_canonical_and_round_trips() -> None:
    payload = encode_pilot_process_scope_normalization(result())

    assert payload.endswith(b"\n")
    assert decode_pilot_process_scope_normalization(payload) == result()
    assert encode_pilot_process_scope_normalization(
        decode_pilot_process_scope_normalization(payload)
    ) == payload


def test_decoder_rejects_unknown_fields_and_noncanonical_bytes() -> None:
    data = json.loads(encode_pilot_process_scope_normalization(result()))
    data["invented"] = True
    with pytest.raises(PilotProcessScopeNormalizationDecodeError):
        decode_pilot_process_scope_normalization(
            (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(PilotProcessScopeNormalizationDecodeError, match="canonical"):
        decode_pilot_process_scope_normalization(
            json.dumps(json.loads(encode_pilot_process_scope_normalization(result()))).encode()
        )


def test_write_is_private_write_once_and_read_verifies_canonical_bytes(tmp_path) -> None:
    path = tmp_path / "process-scope-normalization.json"

    write_pilot_process_scope_normalization(path, result())

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_pilot_process_scope_normalization(path) == result()
    with pytest.raises(FileExistsError):
        write_pilot_process_scope_normalization(path, result())


def test_decoder_rejects_changed_summary_count() -> None:
    data = json.loads(encode_pilot_process_scope_normalization(result()))
    data["role_counts"][0]["event_count"] = 99
    payload = (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()

    with pytest.raises(PilotProcessScopeNormalizationDecodeError):
        decode_pilot_process_scope_normalization(payload)
