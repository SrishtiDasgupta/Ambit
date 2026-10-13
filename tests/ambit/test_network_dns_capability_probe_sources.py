from pathlib import Path

from src.ambit.network_dns_capability_probe import (
    CANDIDATES,
    NetworkDnsCapabilityCandidate,
    NetworkDnsCapabilityResult,
    decode_network_dns_capability_result,
    encode_network_dns_capability_result,
)


ROOT = Path(__file__).resolve().parents[2]
SENSOR = ROOT / "src/ambit/sensors/network"


def test_dns_probe_uses_cgroup_packet_hooks_without_claiming_semantics() -> None:
    bpf = (SENSOR / "network_dns_capability_probe_v01.bpf.c").read_text()
    runner = (SENSOR / "network_dns_capability_probe_v01.c").read_text()

    assert 'SEC("cgroup_skb/egress")' in bpf
    assert 'SEC("cgroup_skb/ingress")' in bpf
    assert "bpf_skb_load_bytes" in bpf
    assert "bpf_program__attach_cgroup" in runner
    assert "bpf_program__set_autoload" in runner
    assert "lstat(argv[1]" in runner
    assert '\\"not-yet-calibrated\\"' in runner


def test_dns_probe_result_round_trips_canonically() -> None:
    result = NetworkDnsCapabilityResult(tuple(
        NetworkDnsCapabilityCandidate(name, capability, 0, 0, 0, 0, True)
        for name, capability in CANDIDATES
    ))
    payload = encode_network_dns_capability_result(result)

    assert decode_network_dns_capability_result(payload) == result
    assert b'"dns_semantic_source":"not-yet-calibrated"' in payload


def test_dns_probe_build_is_strict_and_source_bound() -> None:
    build = (ROOT / "scripts/prepare_network_dns_capability_probe_v01.sh").read_text()

    assert "-Wall -Wextra -Werror -pedantic" in build
    assert "network_dns_capability_probe_v01.bpf.c" in build
    assert "bpf_source_sha256=" in build
    assert "bpf_object_sha256=" in build
    assert "probe_sha256=" in build
