from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.filesystem_capability_probe import (
    FILESYSTEM_CAPABILITY_CANDIDATES_V01,
    FilesystemCapabilityProbeCandidate,
    FilesystemCapabilityProbeResult,
    FilesystemCapabilityProbeValidationError,
    decode_filesystem_capability_probe_result,
    encode_filesystem_capability_probe_result,
)


def candidate(index: int, *, supported: bool = True):
    name, capability = FILESYSTEM_CAPABILITY_CANDIDATES_V01[index]
    status = 0 if supported else -22
    return FilesystemCapabilityProbeCandidate(
        name=name,
        capability=capability,
        open_status=0,
        program_status=0,
        load_status=status,
        attach_status=0 if supported else -125,
        supported=supported,
    )


def result() -> FilesystemCapabilityProbeResult:
    return FilesystemCapabilityProbeResult(
        candidates=tuple(
            candidate(index, supported=index not in (4, 5))
            for index in range(len(FILESYSTEM_CAPABILITY_CANDIDATES_V01))
        )
    )


def test_result_requires_every_frozen_candidate_once_and_in_order() -> None:
    value = result()
    assert tuple((item.name, item.capability) for item in value.candidates) == (
        FILESYSTEM_CAPABILITY_CANDIDATES_V01
    )
    with pytest.raises(FilesystemCapabilityProbeValidationError, match="candidate"):
        replace(value, candidates=value.candidates[:-1])
    with pytest.raises(FilesystemCapabilityProbeValidationError, match="candidate"):
        replace(value, candidates=tuple(reversed(value.candidates)))


def test_supported_requires_open_program_load_and_attach_success() -> None:
    value = candidate(0)
    for field in ("open_status", "program_status", "load_status", "attach_status"):
        with pytest.raises(FilesystemCapabilityProbeValidationError, match="supported"):
            replace(value, **{field: -1})
    failed = candidate(0, supported=False)
    with pytest.raises(FilesystemCapabilityProbeValidationError, match="unsupported"):
        replace(
            failed,
            open_status=0,
            program_status=0,
            load_status=0,
            attach_status=0,
        )


def test_failed_stage_requires_every_later_stage_to_be_unattempted() -> None:
    value = candidate(0, supported=False)
    for changes in (
        {
            "open_status": -2,
            "program_status": 0,
            "load_status": -125,
            "attach_status": -125,
        },
        {
            "open_status": 0,
            "program_status": -2,
            "load_status": 0,
            "attach_status": -125,
        },
        {
            "open_status": 0,
            "program_status": 0,
            "load_status": -22,
            "attach_status": 0,
        },
    ):
        with pytest.raises(
            FilesystemCapabilityProbeValidationError,
            match="stage pipeline",
        ):
            replace(value, **changes)


def test_probe_json_is_strict_canonical_and_round_trips() -> None:
    value = result()
    payload = encode_filesystem_capability_probe_result(value)
    assert payload.endswith(b"\n")
    assert decode_filesystem_capability_probe_result(payload) == value
    with pytest.raises(FilesystemCapabilityProbeValidationError, match="canonical"):
        decode_filesystem_capability_probe_result(payload.replace(b'":', b'": ', 1))


def test_probe_json_rejects_unknown_fields() -> None:
    payload = encode_filesystem_capability_probe_result(result())
    changed = payload[:-2] + b',"unknown":1}\n'
    with pytest.raises(FilesystemCapabilityProbeValidationError, match="field"):
        decode_filesystem_capability_probe_result(changed)
