from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.schemas.sensor_bundle import (
    SensorBundleQualification,
)
from src.ambit.storage.json_sensor_bundle import (
    decode_sensor_channel_outcome,
    decode_sensor_bundle_outcome,
    decode_sensor_bundle_plan,
    decode_sensor_bundle_qualification,
    encode_sensor_channel_outcome,
    encode_sensor_bundle_outcome,
    encode_sensor_bundle_plan,
    encode_sensor_bundle_qualification,
    read_sensor_bundle_plan,
    read_sensor_bundle_outcome,
    read_sensor_bundle_qualification,
    sensor_bundle_plan_sha256,
    sensor_bundle_outcome_sha256,
    write_sensor_bundle_plan,
    write_sensor_bundle_outcome,
    write_sensor_bundle_qualification,
)
from tests.ambit.test_sensor_bundle import OUTCOME_SHA, PLAN_SHA, outcome, plan


def qualification() -> SensorBundleQualification:
    return SensorBundleQualification(
        run_id="run-001",
        sensor_bundle_plan_sha256=PLAN_SHA,
        sensor_bundle_outcome_sha256=OUTCOME_SHA,
        qualified=True,
        failure_codes=(),
    )


def test_plan_outcome_and_qualification_round_trip_canonically() -> None:
    bundle_plan = plan()
    bundle_outcome = outcome()
    bundle_qualification = qualification()

    plan_payload = encode_sensor_bundle_plan(bundle_plan)
    outcome_payload = encode_sensor_bundle_outcome(bundle_outcome)
    qualification_payload = encode_sensor_bundle_qualification(bundle_qualification)

    assert decode_sensor_bundle_plan(plan_payload) == bundle_plan
    assert decode_sensor_bundle_outcome(outcome_payload) == bundle_outcome
    assert decode_sensor_bundle_qualification(qualification_payload) == bundle_qualification
    assert all(
        payload.endswith(b"\n")
        for payload in (plan_payload, outcome_payload, qualification_payload)
    )
    assert sensor_bundle_plan_sha256(bundle_plan) == hashlib.sha256(
        plan_payload
    ).hexdigest()
    assert sensor_bundle_outcome_sha256(bundle_outcome) == hashlib.sha256(
        outcome_payload
    ).hexdigest()


def test_plan_store_is_private_write_once_and_rejects_symlinks(
    tmp_path: Path,
) -> None:
    destination = tmp_path / "sensor-bundle-plan.json"
    write_sensor_bundle_plan(destination, plan())

    assert read_sensor_bundle_plan(destination) == plan()
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_sensor_bundle_plan(destination, plan())

    link = tmp_path / "plan-link.json"
    link.symlink_to(destination)
    with pytest.raises(ValueError, match="regular"):
        read_sensor_bundle_plan(link)


@pytest.mark.parametrize(
    ("filename", "value", "writer", "reader"),
    [
        (
            "sensor-bundle-outcome.json",
            outcome(),
            write_sensor_bundle_outcome,
            read_sensor_bundle_outcome,
        ),
        (
            "sensor-bundle-qualification.json",
            qualification(),
            write_sensor_bundle_qualification,
            read_sensor_bundle_qualification,
        ),
    ],
)
def test_outcome_and_qualification_stores_are_private_and_write_once(
    tmp_path: Path,
    filename,
    value,
    writer,
    reader,
) -> None:
    destination = tmp_path / filename
    writer(destination, value)

    assert reader(destination) == value
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        writer(destination, value)

    link = tmp_path / f"{filename}.link"
    link.symlink_to(destination)
    with pytest.raises(ValueError, match="regular"):
        reader(link)


@pytest.mark.parametrize(
    ("encoder", "decoder", "value"),
    [
        (encode_sensor_bundle_plan, decode_sensor_bundle_plan, plan()),
        (encode_sensor_bundle_outcome, decode_sensor_bundle_outcome, outcome()),
        (
            encode_sensor_bundle_qualification,
            decode_sensor_bundle_qualification,
            qualification(),
        ),
    ],
)
def test_decoder_rejects_noncanonical_or_unknown_fields(
    encoder, decoder, value
) -> None:
    payload = encoder(value)
    with pytest.raises(ValueError, match="invalid|noncanonical"):
        decoder(payload[:-1] + b' ,"unknown":1}\n')
    with pytest.raises(ValueError, match="noncanonical"):
        decoder(payload.replace(b'":', b'": ', 1))


def test_individual_channel_outcome_round_trips_canonically() -> None:
    value = next(item for item in outcome().channels if item.channel.value == "network-service")
    payload = encode_sensor_channel_outcome(value)

    assert decode_sensor_channel_outcome(payload) == value
    with pytest.raises(ValueError, match="noncanonical"):
        decode_sensor_channel_outcome(payload.replace(b'":', b'": ', 1))
