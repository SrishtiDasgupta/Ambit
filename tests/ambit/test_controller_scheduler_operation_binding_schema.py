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
