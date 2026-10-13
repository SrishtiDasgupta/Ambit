from dataclasses import replace

import pytest

from src.ambit.network_dns_capability_probe import (
    CANDIDATES,
    NOT_ATTEMPTED,
    NetworkDnsCapabilityCandidate,
    NetworkDnsCapabilityProbeError,
    NetworkDnsCapabilityResult,
    decode_network_dns_capability_result,
    encode_network_dns_capability_result,
)


def candidate(index: int, *, supported: bool = True) -> NetworkDnsCapabilityCandidate:
    name, capability = CANDIDATES[index]
    return NetworkDnsCapabilityCandidate(
        name=name,
        capability=capability,
        open_status=0,
        program_status=0,
        load_status=0 if supported else -22,
        attach_status=0 if supported else NOT_ATTEMPTED,
        supported=supported,
    )


def result() -> NetworkDnsCapabilityResult:
    return NetworkDnsCapabilityResult((candidate(0), candidate(1, supported=False)))


def test_dns_result_freezes_candidate_order_and_semantic_limit() -> None:
    value = result()

    assert value.dns_semantic_source == "not-yet-calibrated"
    assert tuple((item.name, item.capability) for item in value.candidates) == CANDIDATES
    with pytest.raises(NetworkDnsCapabilityProbeError, match="candidate"):
        replace(value, candidates=tuple(reversed(value.candidates)))
    with pytest.raises(NetworkDnsCapabilityProbeError, match="semantics"):
        replace(value, dns_semantic_source="packet-derived")


def test_dns_result_rejects_contradictory_stage_accounting() -> None:
    supported = candidate(0)

    with pytest.raises(NetworkDnsCapabilityProbeError, match="support"):
        replace(supported, attach_status=-1)
    failed = candidate(1, supported=False)
    with pytest.raises(NetworkDnsCapabilityProbeError, match="pipeline"):
        replace(failed, attach_status=0)
    with pytest.raises(NetworkDnsCapabilityProbeError, match="status"):
        replace(failed, load_status=True)


def test_dns_result_json_is_strict_canonical_and_complete() -> None:
    payload = encode_network_dns_capability_result(result())

    assert payload.endswith(b"\n")
    assert decode_network_dns_capability_result(payload) == result()
    with pytest.raises(NetworkDnsCapabilityProbeError, match="canonical"):
        decode_network_dns_capability_result(payload.replace(b'":', b'": ', 1))
    with pytest.raises(NetworkDnsCapabilityProbeError, match="field"):
        decode_network_dns_capability_result(payload[:-2] + b',"unknown":1}\n')
