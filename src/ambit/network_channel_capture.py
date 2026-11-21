"""Production network-channel finalization across admitted native producers."""

from __future__ import annotations

import enum
from dataclasses import dataclass, replace

from .network_connect_qualification_capture import (
    NetworkConnectQualificationCaptureError,
    build_network_socket_operation_stream,
)
from .network_dns_calibration_capture import (
    NetworkDnsCalibrationCaptureError,
    build_dns_calibration_stream_v01,
)
from .schemas.network_sensor_records import (
    NETWORK_SENSOR_SCHEMA_V02,
    NETWORK_SENSOR_SCHEMA_V05,
    NetworkNameResolutionEvent,
    NetworkOperation,
    NetworkSensorContext,
    NetworkSensorHealth,
    NetworkSensorRecord,
    NetworkSensorStatus,
    NetworkSocketEvent,
)
from .storage.jsonl_network_sensor_records import validate_network_sensor_stream


class NetworkChannelCaptureError(ValueError):
    """Raised when native producer evidence cannot form one channel stream."""


class NetworkChannelComponentRole(str, enum.Enum):
    """Non-overlapping native producer roles admitted to channel v0.1."""

    SOCKET_LIFECYCLE_TRANSFER = "socket-lifecycle-transfer"
    SOCKET_CONNECT_SHUTDOWN = "socket-connect-shutdown"
    DNS = "dns"


@dataclass(frozen=True)
class NetworkChannelComponent:
    role: NetworkChannelComponentRole
    raw_payload: bytes
    terminal_payload: bytes

    def __post_init__(self) -> None:
        if not isinstance(self.role, NetworkChannelComponentRole):
            raise NetworkChannelCaptureError("component role is invalid")
        if not isinstance(self.raw_payload, bytes):
            raise NetworkChannelCaptureError("component raw payload must be bytes")
        if not isinstance(self.terminal_payload, bytes) or not self.terminal_payload:
            raise NetworkChannelCaptureError(
                "component terminal payload must be non-empty bytes"
            )


_SOCKET_OPERATIONS = {
    NetworkChannelComponentRole.SOCKET_LIFECYCLE_TRANSFER: frozenset(
        {
            NetworkOperation.BIND,
            NetworkOperation.LISTEN,
            NetworkOperation.ACCEPT,
            NetworkOperation.SEND,
            NetworkOperation.RECEIVE,
        }
    ),
    NetworkChannelComponentRole.SOCKET_CONNECT_SHUTDOWN: frozenset(
        {NetworkOperation.CONNECT, NetworkOperation.DISCONNECT, NetworkOperation.SHUTDOWN}
    ),
}


def _component_stream(
    context: NetworkSensorContext,
    component: NetworkChannelComponent,
) -> tuple[NetworkSensorRecord, ...]:
    try:
        if component.role is NetworkChannelComponentRole.DNS:
            return build_dns_calibration_stream_v01(
                context, component.raw_payload, component.terminal_payload
            )
        return build_network_socket_operation_stream(
            context, component.raw_payload, component.terminal_payload
        )
    except (
        NetworkConnectQualificationCaptureError,
        NetworkDnsCalibrationCaptureError,
        ValueError,
    ) as exc:
        raise NetworkChannelCaptureError(
            f"{component.role.value} evidence is invalid"
        ) from exc


def _event_key(value: NetworkSocketEvent | NetworkNameResolutionEvent) -> object:
    return replace(value, common=replace(value.common, sequence=1))


def build_production_network_channel_stream(
    context: NetworkSensorContext,
    components: tuple[NetworkChannelComponent, ...],
) -> tuple[NetworkSensorRecord, ...]:
    """Merge the exact production producer set into one accounted raw stream."""

    if not isinstance(context, NetworkSensorContext):
        raise TypeError("context must be NetworkSensorContext")
    if not isinstance(components, tuple) or not all(
        isinstance(item, NetworkChannelComponent) for item in components
    ):
        raise TypeError("components must be NetworkChannelComponent tuple")
    roles = tuple(item.role for item in components)
    if len(roles) != len(NetworkChannelComponentRole) or set(roles) != set(
        NetworkChannelComponentRole
    ):
        raise NetworkChannelCaptureError(
            "production network component set is incomplete or duplicated"
        )

    events: list[
        tuple[NetworkChannelComponentRole, NetworkSocketEvent | NetworkNameResolutionEvent]
    ] = []
    failed_roles: list[str] = []
    terminals: list[NetworkSensorHealth] = []
    for component in sorted(components, key=lambda item: item.role.value):
        stream = _component_stream(context, component)
        terminal = stream[-1]
        if not isinstance(terminal, NetworkSensorHealth) or terminal.status not in (
            NetworkSensorStatus.STOPPED,
            NetworkSensorStatus.FAILED,
        ):
            raise NetworkChannelCaptureError(
                f"{component.role.value} terminal health is invalid"
            )
        component_events = stream[2:-1]
        if component.role is NetworkChannelComponentRole.DNS:
            if not all(
                isinstance(item, NetworkNameResolutionEvent)
                for item in component_events
            ):
                raise NetworkChannelCaptureError("DNS producer emitted socket evidence")
        else:
            allowed = _SOCKET_OPERATIONS[component.role]
            if not all(
                isinstance(item, NetworkSocketEvent) and item.operation in allowed
                for item in component_events
            ):
                raise NetworkChannelCaptureError(
                    f"{component.role.value} emitted an operation outside its role"
                )
        events.extend((component.role, item) for item in component_events)
        terminals.append(terminal)
        if terminal.status is NetworkSensorStatus.FAILED:
            failed_roles.append(component.role.value)

    identities = [_event_key(item) for _, item in events]
    if len(identities) != len(set(identities)):
        raise NetworkChannelCaptureError(
            "producer operation overlap would double-count network evidence"
        )
    ordered = sorted(
        events,
        key=lambda item: (
            item[1].common.boot_ns,
            item[0].value,
            item[1].common.sequence,
        ),
    )
    resequenced = tuple(
        replace(item, common=replace(item.common, sequence=index))
        for index, (_, item) in enumerate(ordered, 1)
    )
    status = (
        NetworkSensorStatus.FAILED
        if failed_roles
        else NetworkSensorStatus.STOPPED
    )
    error_code = (
        "component-incomplete:" + ",".join(sorted(failed_roles))
        if failed_roles
        else None
    )
    unmatched_exits = sum(item.unmatched_socket_exits for item in terminals)
    terminal = NetworkSensorHealth(
        sensor_instance_id=context.sensor_instance_id,
        status=status,
        boot_ns=max(
            (item.boot_ns for item in terminals), default=context.started_boot_ns
        ),
        socket_entries_observed=sum(
            item.socket_entries_observed for item in terminals
        ),
        socket_exits_observed=sum(item.socket_exits_observed for item in terminals),
        pending_socket_operations=sum(
            item.pending_socket_operations for item in terminals
        ),
        name_queries_observed=sum(item.name_queries_observed for item in terminals),
        events_submitted=sum(item.events_submitted for item in terminals),
        ring_reservation_failures=sum(
            item.ring_reservation_failures for item in terminals
        ),
        userspace_events_received=sum(
            item.userspace_events_received for item in terminals
        ),
        abi_records_rejected=sum(item.abi_records_rejected for item in terminals),
        events_written=sum(item.events_written for item in terminals),
        userspace_write_failures=sum(
            item.userspace_write_failures for item in terminals
        ),
        error_code=error_code,
        schema_version=NETWORK_SENSOR_SCHEMA_V05 if unmatched_exits else NETWORK_SENSOR_SCHEMA_V02,
        unmatched_socket_exits=unmatched_exits,
    )
    started = NetworkSensorHealth(
        context.sensor_instance_id,
        NetworkSensorStatus.STARTED,
        context.started_boot_ns,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        0,
        None,
    )
    try:
        return validate_network_sensor_stream(
            (context, started, *resequenced, terminal)
        )
    except ValueError as exc:
        raise NetworkChannelCaptureError(
            "aggregate network accounting is invalid"
        ) from exc
