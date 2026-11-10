from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.schemas.controller_scheduler_operation_binding import (
    ControllerSchedulerOperationBindingError,
    ControllerSchedulerOperationBindingStatus,
)
from src.ambit.storage.json_controller_scheduler_operation_binding import (
    decode_controller_scheduler_operation_binding,
    encode_controller_scheduler_operation_binding,
)
from tests.ambit.test_controller_scheduler_operation_binding import bind


def test_binding_codec_is_canonical_and_exact() -> None:
    value = bind().binding
    payload = encode_controller_scheduler_operation_binding(value)

    assert decode_controller_scheduler_operation_binding(payload) == value
    with pytest.raises(ControllerSchedulerOperationBindingError):
        decode_controller_scheduler_operation_binding(payload + b" ")


def test_unresolved_binding_cannot_retain_promoted_identity() -> None:
    value = bind().binding
    with pytest.raises(
        ControllerSchedulerOperationBindingError,
        match="unresolved binding forbids",
    ):
        replace(
            value,
            status=ControllerSchedulerOperationBindingStatus.UNRESOLVED,
            bound_operation_record_id=value.source_operation_record_id,
        )


def test_confirmed_binding_keeps_exact_host_clock_and_cannot_drop_primitive() -> None:
    value = bind().binding
    assert value.schema_version == "ambit.controller-scheduler-operation-binding/v0.2"
    assert value.source_host == "white-lion-login"
    assert value.clock_source == "CLOCK_BOOTTIME"
    assert value.clock_domain_id.startswith("linux-boottime:")
    for change in ({"clock_source": None}, {"clock_source": "CLOCK_MONOTONIC"},
                   {"clock_domain_id": "boot:" + value.clock_domain_id.split(":", 1)[1]}):
        with pytest.raises(ControllerSchedulerOperationBindingError, match="clock"):
            replace(value, **change)
