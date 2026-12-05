"""Compose native socket and dynamic DNS evidence without erasing source health.

This is evidence composition, not lifecycle or platform qualification. Each
producer retains its context, raw bytes, terminal and sequence namespace. DNS
wire queries remain separate from completed/failed resolution outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass

from .network_channel_capture import NetworkChannelComponentRole, _SOCKET_OPERATIONS
from .network_connect_qualification_capture import build_network_socket_operation_stream
from .network_dns_dynamic_capture import DynamicDnsCapture, build_dynamic_dns_capture
from .schemas.network_sensor_records import (
    NetworkNameResolutionEvent, NetworkSensorContext, NetworkSensorHealth,
    NetworkSensorStatus, NetworkSocketEvent,
)


@dataclass(frozen=True)
class DynamicNetworkComponent:
    role: NetworkChannelComponentRole
    context: NetworkSensorContext
    raw_payload: bytes
    terminal_payload: bytes

    def __post_init__(self) -> None:
        if (not isinstance(self.role, NetworkChannelComponentRole)
                or not isinstance(self.context, NetworkSensorContext)
                or not isinstance(self.raw_payload, bytes)
                or not isinstance(self.terminal_payload, bytes) or not self.terminal_payload):
            raise ValueError("dynamic network component is invalid")


@dataclass(frozen=True)
class SourcedNetworkEvent:
    role: NetworkChannelComponentRole
    event: NetworkSocketEvent | NetworkNameResolutionEvent


@dataclass(frozen=True)
class DynamicNetworkCapture:
    sources: tuple[DynamicNetworkComponent, ...]
    events: tuple[SourcedNetworkEvent, ...]
    socket_terminals: tuple[tuple[NetworkChannelComponentRole, NetworkSensorHealth], ...]
    dns: DynamicDnsCapture | None
    failed_roles: tuple[NetworkChannelComponentRole, ...]

    @property
    def source_clean(self) -> bool:
        return not self.failed_roles


def _scope(context: NetworkSensorContext) -> tuple[object, ...]:
    return (context.cluster_name, context.node_name, context.boot_id,
            context.kernel_release, context.btf_sha256, context.capture_contract,
            context.scope_type, context.scope_match, context.target_cgroup_id,
            context.target_cgroup_path)


def build_dynamic_network_capture(
    components: tuple[DynamicNetworkComponent, ...],
    *, expected_roles: frozenset[NetworkChannelComponentRole] = frozenset(NetworkChannelComponentRole),
) -> DynamicNetworkCapture:
    """Require exactly the declared native sources, defaulting to the full instrument.

    Callers must separately verify artifact digests, host custody and capture
    intervals. A clean result here does not prove controller lifetime coverage.
    """
    if (not isinstance(components, tuple)
            or not all(isinstance(item, DynamicNetworkComponent) for item in components)
            or not expected_roles or not expected_roles <= frozenset(NetworkChannelComponentRole)
            or len(components) != len(expected_roles)
            or {item.role for item in components} != expected_roles):
        raise ValueError("dynamic network component set is incomplete or duplicated")
    sources = tuple(sorted(components, key=lambda item: item.role.value))
    if any(item.context.collector_euid != 0 or _scope(item.context) != _scope(sources[0].context)
           for item in sources):
        raise ValueError("dynamic network context host or scope disagrees")
    instances = [item.context.sensor_instance_id for item in sources]
    if len(set(instances)) != len(instances):
        raise ValueError("dynamic network producer instance is duplicated")
    events: list[SourcedNetworkEvent] = []
    terminals: list[tuple[NetworkChannelComponentRole, NetworkSensorHealth]] = []
    failed: list[NetworkChannelComponentRole] = []
    dns = None
    for source in sources:
        if source.role is NetworkChannelComponentRole.DNS:
            dns = build_dynamic_dns_capture(source.context, source.raw_payload, source.terminal_payload)
            status = dns.status
            current = dns.events
        else:
            stream = build_network_socket_operation_stream(
                source.context, source.raw_payload, source.terminal_payload)
            terminal = stream[-1]
            if not isinstance(terminal, NetworkSensorHealth):
                raise ValueError("dynamic network socket terminal is invalid")
            current = stream[2:-1]
            if any(not isinstance(item, NetworkSocketEvent)
                   or item.operation not in _SOCKET_OPERATIONS[source.role] for item in current):
                raise ValueError("dynamic network socket operation is outside its producer role")
            terminals.append((source.role, terminal))
            status = terminal.status
        if status not in (NetworkSensorStatus.STOPPED, NetworkSensorStatus.FAILED):
            raise ValueError("dynamic network terminal status is invalid")
        if status is NetworkSensorStatus.FAILED:
            failed.append(source.role)
        events.extend(SourcedNetworkEvent(source.role, item) for item in current)
    # This is presentation order within one boot clock, not a causal join.
    events.sort(key=lambda item: (item.event.common.boot_ns, item.role.value,
                                 item.event.common.sequence))
    return DynamicNetworkCapture(sources, tuple(events), tuple(terminals), dns, tuple(failed))
