"""Canonical JSON and bounded binary framing for launch transport."""

from __future__ import annotations

import json
import struct
from datetime import datetime, timezone

from ..schemas.production_distributed_launch_transport import (
    PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01,
    ProductionDistributedLaunchTransportAbort,
    ProductionDistributedLaunchTransportEnvelope,
    ProductionDistributedLaunchTransportSession,
    ProductionDistributedReadinessTransportSession,
    ProductionDistributedLaunchTransportValidationError,
    ProductionLaunchTransportDirection,
    ProductionLaunchTransportMessageType,
)


_MAX_ENVELOPE_BYTES = 16 * 1024
_MAX_PAYLOAD_BYTES = 1024 * 1024


class ProductionDistributedLaunchTransportDecodeError(ValueError):
    """Raised for invalid, noncanonical, or oversized transport bytes."""


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode(
        "utf-8"
    )


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("time")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    if result.tzinfo is None or result.utcoffset() != timezone.utc.utcoffset(result):
        raise ValueError("time")
    return result


def encode_production_distributed_launch_transport_record(
    value: ProductionDistributedLaunchTransportSession
    | ProductionDistributedReadinessTransportSession
    | ProductionDistributedLaunchTransportEnvelope
    | ProductionDistributedLaunchTransportAbort,
) -> bytes:
    """Encode one canonical transport metadata record."""

    common = {
        "schema_version": value.schema_version,
        "run_id": value.run_id,
        "job_id": value.job_id,
        "step_id": value.step_id,
        "node_name": value.node_name,
    }
    if isinstance(value, ProductionDistributedLaunchTransportSession):
        document = common | {
            "record_type": "transport-session",
            "boot_id": value.boot_id,
            "session_nonce": value.session_nonce,
            "plan_sha256": value.plan_sha256,
            "allocation_authorization_sha256": (
                value.allocation_authorization_sha256
            ),
            "peer_certificate_sha256": value.peer_certificate_sha256,
            "transport_implementation_sha256": (
                value.transport_implementation_sha256
            ),
            "established_at_utc": _time(value.established_at_utc),
        }
    elif isinstance(value, ProductionDistributedReadinessTransportSession):
        document = common | {
            "record_type": "readiness-transport-session",
            "boot_id": value.boot_id,
            "session_nonce": value.session_nonce,
            "plan_sha256": value.plan_sha256,
            "peer_certificate_sha256": value.peer_certificate_sha256,
            "transport_implementation_sha256": (
                value.transport_implementation_sha256
            ),
            "established_at_utc": _time(value.established_at_utc),
        }
    elif isinstance(value, ProductionDistributedLaunchTransportEnvelope):
        document = common | {
            "record_type": "transport-envelope",
            "session_sha256": value.session_sha256,
            "direction": value.direction.value,
            "message_type": value.message_type.value,
            "sequence": value.sequence,
            "payload_sha256": value.payload_sha256,
            "sent_at_utc": _time(value.sent_at_utc),
        }
    elif isinstance(value, ProductionDistributedLaunchTransportAbort):
        document = common | {
            "record_type": "transport-abort",
            "reason_code": value.reason_code,
            "detail_sha256": value.detail_sha256,
            "observed_at_utc": _time(value.observed_at_utc),
        }
    else:
        raise TypeError("value must be launch transport metadata")
    return _canonical(document)


def decode_production_distributed_launch_transport_record(
    payload: bytes,
) -> ProductionDistributedLaunchTransportSession | ProductionDistributedReadinessTransportSession | ProductionDistributedLaunchTransportEnvelope | ProductionDistributedLaunchTransportAbort:
    """Decode only exact canonical transport metadata."""

    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = json.loads(payload)
        if (
            not isinstance(document, dict)
            or document.get("schema_version")
            != PRODUCTION_DISTRIBUTED_LAUNCH_TRANSPORT_SCHEMA_V01
        ):
            raise ValueError("schema")
        common = {
            "schema_version", "record_type", "run_id", "job_id", "step_id",
            "node_name",
        }
        kind = document.get("record_type")
        if kind == "transport-session":
            if set(document) != common | {
                "boot_id", "session_nonce", "plan_sha256",
                "allocation_authorization_sha256", "peer_certificate_sha256",
                "transport_implementation_sha256", "established_at_utc",
            }:
                raise ValueError("fields")
            result: ProductionDistributedLaunchTransportSession | ProductionDistributedReadinessTransportSession | ProductionDistributedLaunchTransportEnvelope | ProductionDistributedLaunchTransportAbort = ProductionDistributedLaunchTransportSession(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                boot_id=document["boot_id"], session_nonce=document["session_nonce"],
                plan_sha256=document["plan_sha256"],
                allocation_authorization_sha256=document["allocation_authorization_sha256"],
                peer_certificate_sha256=document["peer_certificate_sha256"],
                transport_implementation_sha256=document["transport_implementation_sha256"],
                established_at_utc=_parse_time(document["established_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "readiness-transport-session":
            if set(document) != common | {
                "boot_id", "session_nonce", "plan_sha256",
                "peer_certificate_sha256", "transport_implementation_sha256",
                "established_at_utc",
            }:
                raise ValueError("fields")
            result = ProductionDistributedReadinessTransportSession(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                boot_id=document["boot_id"], session_nonce=document["session_nonce"],
                plan_sha256=document["plan_sha256"],
                peer_certificate_sha256=document["peer_certificate_sha256"],
                transport_implementation_sha256=document[
                    "transport_implementation_sha256"
                ],
                established_at_utc=_parse_time(document["established_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "transport-envelope":
            if set(document) != common | {
                "session_sha256", "direction", "message_type", "sequence",
                "payload_sha256", "sent_at_utc",
            }:
                raise ValueError("fields")
            result = ProductionDistributedLaunchTransportEnvelope(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                session_sha256=document["session_sha256"],
                direction=ProductionLaunchTransportDirection(document["direction"]),
                message_type=ProductionLaunchTransportMessageType(document["message_type"]),
                sequence=document["sequence"], payload_sha256=document["payload_sha256"],
                sent_at_utc=_parse_time(document["sent_at_utc"]),
                schema_version=document["schema_version"],
            )
        elif kind == "transport-abort":
            if set(document) != common | {
                "reason_code", "detail_sha256", "observed_at_utc",
            }:
                raise ValueError("fields")
            result = ProductionDistributedLaunchTransportAbort(
                run_id=document["run_id"], job_id=document["job_id"],
                step_id=document["step_id"], node_name=document["node_name"],
                reason_code=document["reason_code"],
                detail_sha256=document["detail_sha256"],
                observed_at_utc=_parse_time(document["observed_at_utc"]),
                schema_version=document["schema_version"],
            )
        else:
            raise ValueError("record type")
    except (
        AttributeError, KeyError, TypeError, ValueError, UnicodeDecodeError,
        json.JSONDecodeError, ProductionDistributedLaunchTransportValidationError,
    ) as exc:
        raise ProductionDistributedLaunchTransportDecodeError(
            "distributed launch transport record is invalid"
        ) from exc
    if encode_production_distributed_launch_transport_record(result) != payload:
        raise ProductionDistributedLaunchTransportDecodeError(
            "distributed launch transport record is noncanonical"
        )
    return result


def encode_production_distributed_launch_transport_frame(
    envelope: ProductionDistributedLaunchTransportEnvelope, payload: bytes
) -> bytes:
    """Frame one bounded envelope and its digest-bound opaque payload."""

    if not isinstance(payload, bytes) or len(payload) > _MAX_PAYLOAD_BYTES:
        raise ValueError("transport payload is invalid or oversized")
    envelope_bytes = encode_production_distributed_launch_transport_record(envelope)
    if len(envelope_bytes) > _MAX_ENVELOPE_BYTES:
        raise ValueError("transport envelope is oversized")
    return struct.pack(">II", len(envelope_bytes), len(payload)) + envelope_bytes + payload


def decode_production_distributed_launch_transport_frame(
    frame: bytes,
) -> tuple[ProductionDistributedLaunchTransportEnvelope, bytes]:
    """Decode one complete bounded frame without accepting trailing bytes."""

    if not isinstance(frame, bytes) or len(frame) < 8:
        raise ProductionDistributedLaunchTransportDecodeError(
            "distributed launch transport frame is truncated"
        )
    envelope_size, payload_size = struct.unpack(">II", frame[:8])
    if envelope_size > _MAX_ENVELOPE_BYTES or payload_size > _MAX_PAYLOAD_BYTES:
        raise ProductionDistributedLaunchTransportDecodeError(
            "distributed launch transport frame is oversized"
        )
    boundary = 8 + envelope_size
    if len(frame) != boundary + payload_size:
        raise ProductionDistributedLaunchTransportDecodeError(
            "distributed launch transport frame length disagrees"
        )
    envelope = decode_production_distributed_launch_transport_record(
        frame[8:boundary]
    )
    if not isinstance(envelope, ProductionDistributedLaunchTransportEnvelope):
        raise ProductionDistributedLaunchTransportDecodeError(
            "transport frame does not contain an envelope"
        )
    return envelope, frame[boundary:]
