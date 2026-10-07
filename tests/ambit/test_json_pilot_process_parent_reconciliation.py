from __future__ import annotations

import json

import pytest

from src.ambit.pilot_process_parent_reconciliation import (
    reconcile_pilot_process_parents,
)
from src.ambit.storage.json_pilot_process_parent_reconciliation import (
    PilotProcessParentReconciliationDecodeError,
    decode_pilot_process_parent_reconciliation,
    encode_pilot_process_parent_reconciliation,
    read_pilot_process_parent_reconciliation,
    write_pilot_process_parent_reconciliation,
)
from tests.ambit.test_pilot_process_parent_reconciliation import (
    SOURCE_SHA256,
    projection,
)


def value():
    return reconcile_pilot_process_parents(
        projection=projection(), source_projection_sha256=SOURCE_SHA256
    )


def test_canonical_round_trip_and_write_once(tmp_path) -> None:
    expected = value()
    payload = encode_pilot_process_parent_reconciliation(expected)
    assert decode_pilot_process_parent_reconciliation(payload) == expected

    path = tmp_path / "process-parent-reconciliation.json"
    write_pilot_process_parent_reconciliation(path, expected)
    assert read_pilot_process_parent_reconciliation(path) == expected
    with pytest.raises(FileExistsError):
        write_pilot_process_parent_reconciliation(path, expected)


def test_decoder_rejects_noncanonical_and_misaccounted_payload() -> None:
    payload = encode_pilot_process_parent_reconciliation(value())
    with pytest.raises(PilotProcessParentReconciliationDecodeError):
        decode_pilot_process_parent_reconciliation(payload + b" ")

    changed = json.loads(payload)
    changed["source_process_spawn_count"] = 999
    changed_payload = (
        json.dumps(changed, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    with pytest.raises(PilotProcessParentReconciliationDecodeError):
        decode_pilot_process_parent_reconciliation(changed_payload)

    reordered = json.loads(payload)
    reordered["relationships"].reverse()
    reordered_payload = (
        json.dumps(reordered, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    with pytest.raises(PilotProcessParentReconciliationDecodeError):
        decode_pilot_process_parent_reconciliation(reordered_payload)
