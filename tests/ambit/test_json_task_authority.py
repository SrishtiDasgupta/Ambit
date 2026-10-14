from __future__ import annotations

import json
from dataclasses import replace

import pytest

from src.ambit.schemas.task_authority import TaskAuthorityValidationError
from src.ambit.storage.json_task_authority import (
    decode_authority_bindings,
    decode_authority_observations,
    decode_task_authority_report,
    decode_task_authority_contract,
    encode_authority_bindings,
    encode_authority_observations,
    encode_task_authority_report,
    encode_task_authority_contract,
)
from src.ambit.task_authority_evaluator import evaluate_task_authority
from tests.ambit.test_task_authority import (
    bindings,
    contract,
    matched_resolution,
    observation,
)


def test_contract_and_bindings_round_trip_canonically() -> None:
    contract_payload = encode_task_authority_contract(contract())
    bindings_payload = encode_authority_bindings(bindings())
    assert decode_task_authority_contract(contract_payload) == contract()
    assert decode_authority_bindings(bindings_payload) == bindings()
    assert contract_payload.endswith(b"\n")
    assert bindings_payload.endswith(b"\n")


def test_authority_report_round_trips_canonically() -> None:
    report = evaluate_task_authority(
        contract=contract(),
        bindings=bindings(),
        observations=((observation(), matched_resolution()),),
    )
    payload = encode_task_authority_report(report)
    assert decode_task_authority_report(payload) == report


def test_authority_observation_stream_round_trips_canonically() -> None:
    values = (observation(2), observation(1))
    payload = encode_authority_observations(values)
    assert decode_authority_observations(payload) == (observation(1), observation(2))


def test_empty_authority_observation_stream_is_canonical() -> None:
    assert encode_authority_observations(()) == b""
    assert decode_authority_observations(b"") == ()


def test_authority_observation_stream_rejects_duplicate_source_operation() -> None:
    with pytest.raises(TaskAuthorityValidationError, match="source operations"):
        encode_authority_observations(
            (
                observation(1),
                replace(
                    observation(2),
                    source_operation_record_id=(
                        observation(1).source_operation_record_id
                    ),
                ),
            )
        )


@pytest.mark.parametrize(
    ("encoder", "decoder", "value"),
    (
        (encode_task_authority_contract, decode_task_authority_contract, contract()),
        (encode_authority_bindings, decode_authority_bindings, bindings()),
    ),
)
def test_codec_rejects_unknown_fields_and_noncanonical_bytes(
    encoder: object, decoder: object, value: object
) -> None:
    payload = encoder(value)  # type: ignore[operator]
    document = json.loads(payload)
    document["invented"] = True
    with pytest.raises(TaskAuthorityValidationError):
        decoder(  # type: ignore[operator]
            (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(TaskAuthorityValidationError):
        decoder(payload.replace(b'{"', b'{ "', 1))  # type: ignore[operator]
