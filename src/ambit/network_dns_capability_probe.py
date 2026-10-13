"""Canonical result contract for the cgroup-v2 DNS packet-hook probe."""

from __future__ import annotations

import json
from dataclasses import dataclass


SCHEMA = "ambit.network-dns-capability-probe/v0.1"
SCOPE = "cgroup-v2-load-attach-and-minimal-packet-read"
DNS_SOURCE = "not-yet-calibrated"
NOT_ATTEMPTED = -125
CANDIDATES = (
    (
        "ambit_probe_cgroup_skb_egress_packet_prefix",
        "cgroup-skb-egress-packet-prefix-read",
    ),
    (
        "ambit_probe_cgroup_skb_ingress_packet_prefix",
        "cgroup-skb-ingress-packet-prefix-read",
    ),
)


class NetworkDnsCapabilityProbeError(ValueError):
    """Raised when DNS capability evidence is malformed or contradictory."""


@dataclass(frozen=True)
class NetworkDnsCapabilityCandidate:
    name: str
    capability: str
    open_status: int
    program_status: int
    load_status: int
    attach_status: int
    supported: bool

    def __post_init__(self) -> None:
        if (self.name, self.capability) not in CANDIDATES:
            raise NetworkDnsCapabilityProbeError("unknown DNS probe candidate")
        statuses = (
            self.open_status,
            self.program_status,
            self.load_status,
            self.attach_status,
        )
        if any(
            isinstance(item, bool) or not isinstance(item, int) or item > 0
            for item in statuses
        ):
            raise NetworkDnsCapabilityProbeError("DNS probe status is invalid")
        if not isinstance(self.supported, bool):
            raise NetworkDnsCapabilityProbeError("supported is invalid")
        if self.supported != all(item == 0 for item in statuses):
            raise NetworkDnsCapabilityProbeError("DNS probe support contradicts stages")
        failed = next((i for i, item in enumerate(statuses) if item != 0), None)
        if failed is not None and any(item != NOT_ATTEMPTED for item in statuses[failed + 1 :]):
            raise NetworkDnsCapabilityProbeError("DNS probe stage pipeline is contradictory")


@dataclass(frozen=True)
class NetworkDnsCapabilityResult:
    candidates: tuple[NetworkDnsCapabilityCandidate, ...]
    dns_semantic_source: str = DNS_SOURCE
    probe_scope: str = SCOPE
    schema_version: str = SCHEMA

    def __post_init__(self) -> None:
        if self.schema_version != SCHEMA or self.probe_scope != SCOPE:
            raise NetworkDnsCapabilityProbeError("unsupported DNS probe contract")
        if self.dns_semantic_source != DNS_SOURCE:
            raise NetworkDnsCapabilityProbeError("capability cannot claim DNS semantics")
        if tuple((item.name, item.capability) for item in self.candidates) != CANDIDATES:
            raise NetworkDnsCapabilityProbeError("DNS candidate set or order disagrees")


def encode_network_dns_capability_result(value: NetworkDnsCapabilityResult) -> bytes:
    return (
        json.dumps(
            {
                "candidates": [item.__dict__ for item in value.candidates],
                "dns_semantic_source": value.dns_semantic_source,
                "probe_scope": value.probe_scope,
                "schema_version": value.schema_version,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()


def decode_network_dns_capability_result(payload: bytes) -> NetworkDnsCapabilityResult:
    try:
        root = json.loads(payload)
        if not isinstance(root, dict) or set(root) != {
            "candidates",
            "dns_semantic_source",
            "probe_scope",
            "schema_version",
        }:
            raise NetworkDnsCapabilityProbeError("DNS probe field set is invalid")
        raw = root["candidates"]
        if not isinstance(raw, list):
            raise NetworkDnsCapabilityProbeError("DNS candidates are invalid")
        candidates = tuple(NetworkDnsCapabilityCandidate(**item) for item in raw)
        result = NetworkDnsCapabilityResult(
            candidates,
            root["dns_semantic_source"],
            root["probe_scope"],
            root["schema_version"],
        )
    except NetworkDnsCapabilityProbeError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
        raise NetworkDnsCapabilityProbeError("DNS probe JSON is invalid") from exc
    if encode_network_dns_capability_result(result) != payload:
        raise NetworkDnsCapabilityProbeError("DNS probe JSON is not canonical")
    return result
