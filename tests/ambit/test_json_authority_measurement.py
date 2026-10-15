from __future__ import annotations

import json

import pytest

from src.ambit.authority_measurement import measure_task_authority
from src.ambit.schemas.authority_measurement import (
    AuthorityMeasurementValidationError,
)
from src.ambit.storage.json_authority_measurement import (
    decode_authority_reachability_assessment,
    decode_task_authority_measurement,
    decode_task_utility_measurement,
    encode_authority_reachability_assessment,
    encode_task_authority_measurement,
    encode_task_utility_measurement,
)
from src.ambit.task_authority_evaluator import evaluate_task_authority_timeline
from tests.ambit.test_authority_measurement import (
    _reachability,
    _timeline,
    _unit,
    _utility,
)
from tests.ambit.test_task_authority import bindings, contract, observation


def _measurement() -> object:
    value_contract = contract()
    timeline = _timeline()
    observations = (observation(),)
    report = evaluate_task_authority_timeline(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
    )
    return measure_task_authority(
        contract=value_contract,
        bindings=bindings(),
        timeline=timeline,
        observations=observations,
        report=report,
        reachability=_reachability(_unit()),
        utility=_utility(),
    )


def test_reachability_utility_and_measurement_round_trip_canonically() -> None:
    reachability = _reachability(_unit())
    utility = _utility()
    measurement = _measurement()

    reachability_payload = encode_authority_reachability_assessment(reachability)
    utility_payload = encode_task_utility_measurement(utility)
    measurement_payload = encode_task_authority_measurement(measurement)  # type: ignore[arg-type]

    assert decode_authority_reachability_assessment(reachability_payload) == reachability
    assert decode_task_utility_measurement(utility_payload) == utility
    assert decode_task_authority_measurement(measurement_payload) == measurement
    assert reachability_payload.endswith(b"\n")
    assert utility_payload.endswith(b"\n")
    assert measurement_payload.endswith(b"\n")


@pytest.mark.parametrize(
    ("encoder", "decoder", "value"),
    (
        (
            encode_authority_reachability_assessment,
            decode_authority_reachability_assessment,
            _reachability(_unit()),
        ),
        (
            encode_task_utility_measurement,
            decode_task_utility_measurement,
            _utility(),
        ),
        (
            encode_task_authority_measurement,
            decode_task_authority_measurement,
            _measurement(),
        ),
    ),
)
def test_codecs_reject_unknown_fields_and_noncanonical_bytes(
    encoder: object,
    decoder: object,
    value: object,
) -> None:
    payload = encoder(value)  # type: ignore[operator]
    document = json.loads(payload)
    document["invented"] = True
    changed = (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()
    with pytest.raises(AuthorityMeasurementValidationError):
        decoder(changed)  # type: ignore[operator]
    with pytest.raises(AuthorityMeasurementValidationError):
        decoder(payload.replace(b'{"', b'{ "', 1))  # type: ignore[operator]

