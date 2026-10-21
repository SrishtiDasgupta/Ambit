from __future__ import annotations

import json

import pytest

from tests.ambit.test_production_negative_acceptance import plan, results

from src.ambit.production_negative_acceptance import (
    evaluate_production_negative_acceptance,
)
from src.ambit.storage.json_production_negative_acceptance import (
    ProductionNegativeAcceptanceDecodeError,
    decode_negative_acceptance_plan,
    decode_negative_acceptance_report,
    decode_negative_acceptance_results,
    encode_negative_acceptance_plan,
    encode_negative_acceptance_report,
    encode_negative_acceptance_results,
)


def test_negative_acceptance_codecs_are_canonical_and_round_trip() -> None:
    frozen = plan()
    observed = results()
    report = evaluate_production_negative_acceptance(
        plan=frozen,
        plan_sha256="f" * 64,
        results=observed,
    )

    assert decode_negative_acceptance_plan(
        encode_negative_acceptance_plan(frozen)
    ) == frozen
    assert decode_negative_acceptance_results(
        encode_negative_acceptance_results(observed)
    ) == observed
    assert decode_negative_acceptance_report(
        encode_negative_acceptance_report(report)
    ) == report


@pytest.mark.parametrize(
    "encoder,decoder,value",
    (
        (encode_negative_acceptance_plan, decode_negative_acceptance_plan, plan()),
        (
            encode_negative_acceptance_results,
            decode_negative_acceptance_results,
            results(),
        ),
        (
            encode_negative_acceptance_report,
            decode_negative_acceptance_report,
            evaluate_production_negative_acceptance(
                plan=plan(),
                plan_sha256="f" * 64,
                results=results(),
            ),
        ),
    ),
)
def test_negative_acceptance_codecs_reject_noncanonical_json(
    encoder,
    decoder,
    value,
) -> None:
    payload = encoder(value)
    document = json.loads(payload)
    noncanonical = (json.dumps(document, indent=2) + "\n").encode()

    with pytest.raises(
        ProductionNegativeAcceptanceDecodeError,
        match="noncanonical",
    ):
        decoder(noncanonical)


def test_negative_acceptance_codecs_reject_unknown_fields() -> None:
    document = json.loads(encode_negative_acceptance_plan(plan()))
    document["invented"] = True
    payload = (
        json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()

    with pytest.raises(
        ProductionNegativeAcceptanceDecodeError,
        match="invalid",
    ):
        decode_negative_acceptance_plan(payload)

