from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.network_capability_probe import (
    NETWORK_CAPABILITY_CANDIDATES_V01,
    NetworkCapabilityProbeCandidate,
    NetworkCapabilityProbeResult,
    NetworkCapabilityProbeValidationError,
    decode_network_capability_probe_result,
    encode_network_capability_probe_result,
)


def candidate(index: int, *, supported: bool = True) -> NetworkCapabilityProbeCandidate:
    name, capability = NETWORK_CAPABILITY_CANDIDATES_V01[index]
    return NetworkCapabilityProbeCandidate(
        name=name,
        capability=capability,
        open_status=0,
        program_status=0,
        load_status=0 if supported else -22,
        attach_status=0 if supported else -125,
        supported=supported,
    )


def result() -> NetworkCapabilityProbeResult:
    return NetworkCapabilityProbeResult(
        candidates=tuple(
            candidate(index, supported=index not in (15, 18))
            for index in range(len(NETWORK_CAPABILITY_CANDIDATES_V01))
        )
    )


def test_result_freezes_scope_dns_limit_and_candidate_order() -> None:
    value = result()
    assert value.probe_scope == "load-attach-and-minimal-sockaddr-read"
    assert value.dns_semantic_source == "not-tested-by-kernel-hook-probe"
    assert tuple((item.name, item.capability) for item in value.candidates) == (
        NETWORK_CAPABILITY_CANDIDATES_V01
    )
    with pytest.raises(NetworkCapabilityProbeValidationError, match="candidate"):
        replace(value, candidates=value.candidates[:-1])


def test_supported_and_failed_stage_pipeline_are_consistent() -> None:
    value = candidate(0)
    for field in ("open_status", "program_status", "load_status", "attach_status"):
        with pytest.raises(NetworkCapabilityProbeValidationError, match="supported"):
            replace(value, **{field: -1})
    failed = candidate(0, supported=False)
    with pytest.raises(NetworkCapabilityProbeValidationError, match="stage pipeline"):
        replace(failed, attach_status=0)


def test_probe_json_is_strict_canonical_and_round_trips() -> None:
    value = result()
    payload = encode_network_capability_probe_result(value)
    assert payload.endswith(b"\n")
    assert decode_network_capability_probe_result(payload) == value
    with pytest.raises(NetworkCapabilityProbeValidationError, match="canonical"):
        decode_network_capability_probe_result(payload.replace(b'":', b'": ', 1))


def test_probe_json_rejects_unknown_fields() -> None:
    payload = encode_network_capability_probe_result(result())
    changed = payload[:-2] + b',"unknown":1}\n'
    with pytest.raises(NetworkCapabilityProbeValidationError, match="field"):
        decode_network_capability_probe_result(changed)
