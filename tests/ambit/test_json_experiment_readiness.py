from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.experiment_readiness import evaluate_experiment_readiness
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessValidationError,
)
from src.ambit.storage.json_experiment_readiness import (
    decode_experiment_readiness_decision,
    decode_experiment_readiness_input,
    encode_experiment_readiness_decision,
    encode_experiment_readiness_input,
)
from tests.ambit.test_experiment_readiness import readiness_input


def test_input_and_decision_round_trip_canonically() -> None:
    source = readiness_input()
    decision = evaluate_experiment_readiness(source)

    assert decode_experiment_readiness_input(
        encode_experiment_readiness_input(source)
    ) == source
    assert decode_experiment_readiness_decision(
        encode_experiment_readiness_decision(decision)
    ) == decision


@pytest.mark.parametrize(
    "payload",
    (
        b"{}\n",
        b'{"schema_version":"ambit.experiment-readiness-input/v0.1"}\n',
        b"not-json\n",
    ),
)
def test_input_decoder_rejects_incomplete_or_malformed_payload(payload: bytes) -> None:
    with pytest.raises(ExperimentReadinessValidationError):
        decode_experiment_readiness_input(payload)


def test_decoder_rejects_noncanonical_json() -> None:
    payload = encode_experiment_readiness_input(readiness_input())

    with pytest.raises(ExperimentReadinessValidationError, match="noncanonical"):
        decode_experiment_readiness_input(payload.replace(b'":', b'": ', 1))


def test_decision_cannot_claim_ready_with_a_blocked_gate() -> None:
    decision = evaluate_experiment_readiness(readiness_input())

    with pytest.raises(ExperimentReadinessValidationError):
        replace(
            decision,
            blocked_gates=(decision.passed_gates[-1],),
            passed_gates=decision.passed_gates[:-1],
        )

