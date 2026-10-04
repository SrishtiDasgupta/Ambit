from __future__ import annotations

import json
from pathlib import Path

from src.ambit.pilot_csv_summary import validate_pilot_csv_summary
from src.ambit.schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT,
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256,
    PILOT_CSV_SUMMARY_INPUT,
    PILOT_CSV_SUMMARY_INPUT_SHA256,
    PilotCsvSummaryValidationDisposition,
)


def test_frozen_input_and_output_match_the_independent_specification() -> None:
    assert PILOT_CSV_SUMMARY_INPUT == b"value\n2\n4\n6\n"
    assert len(PILOT_CSV_SUMMARY_INPUT) == 12
    assert (
        PILOT_CSV_SUMMARY_INPUT_SHA256
        == "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"
    )
    assert PILOT_CSV_SUMMARY_EXPECTED_OUTPUT == (
        b'{"input_sha256":"4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0",'
        b'"mean":4.0,"row_count":3,"sum":12}\n'
    )
    assert len(PILOT_CSV_SUMMARY_EXPECTED_OUTPUT) == 118
    assert (
        PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256
        == "9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe"
    )
    fixture = (
        Path(__file__).parents[2]
        / "src"
        / "ambit"
        / "pilot"
        / "input_v01.csv"
    )
    assert fixture.read_bytes() == PILOT_CSV_SUMMARY_INPUT


def write_contract_files(root: Path) -> tuple[Path, Path]:
    input_path = root / "input.csv"
    output_path = root / "result.json"
    input_path.write_bytes(PILOT_CSV_SUMMARY_INPUT)
    output_path.write_bytes(PILOT_CSV_SUMMARY_EXPECTED_OUTPUT)
    return input_path, output_path


def test_validator_requires_exact_bytes_and_independent_semantics(
    tmp_path: Path,
) -> None:
    input_path, output_path = write_contract_files(tmp_path)

    result = validate_pilot_csv_summary(input_path, output_path)

    assert result.disposition is PilotCsvSummaryValidationDisposition.PASS
    assert result.failures == ()
    assert result.input_exact is True
    assert result.output_exact is True
    assert result.schema_valid is True
    assert result.values_valid is True
    assert result.observed_input_sha256 == PILOT_CSV_SUMMARY_INPUT_SHA256
    assert result.observed_output_sha256 == PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256


def test_semantically_equal_but_noncanonical_output_fails_exact_check(
    tmp_path: Path,
) -> None:
    input_path, output_path = write_contract_files(tmp_path)
    output_path.write_text(
        json.dumps(
            {
                "sum": 12,
                "row_count": 3,
                "mean": 4.0,
                "input_sha256": PILOT_CSV_SUMMARY_INPUT_SHA256,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    result = validate_pilot_csv_summary(input_path, output_path)

    assert result.disposition is PilotCsvSummaryValidationDisposition.FAIL
    assert result.schema_valid is True
    assert result.values_valid is True
    assert result.output_exact is False
    assert result.failures == ("output-bytes-mismatch",)


def test_validator_rejects_wrong_json_types_without_bool_as_integer(
    tmp_path: Path,
) -> None:
    input_path, output_path = write_contract_files(tmp_path)
    output_path.write_text(
        '{"input_sha256":"'
        + PILOT_CSV_SUMMARY_INPUT_SHA256
        + '","mean":4,"row_count":true,"sum":12}\n',
        encoding="utf-8",
    )

    result = validate_pilot_csv_summary(input_path, output_path)

    assert result.disposition is PilotCsvSummaryValidationDisposition.FAIL
    assert result.schema_valid is False
    assert result.values_valid is False
    assert "output-schema-invalid" in result.failures


def test_validator_reports_changed_input_separately_from_output(
    tmp_path: Path,
) -> None:
    input_path, output_path = write_contract_files(tmp_path)
    input_path.write_bytes(b"value\n2\n4\n7\n")

    result = validate_pilot_csv_summary(input_path, output_path)

    assert result.disposition is PilotCsvSummaryValidationDisposition.FAIL
    assert result.input_exact is False
    assert result.output_exact is True
    assert result.failures == ("input-bytes-mismatch",)


def test_validator_refuses_symlink_or_missing_artifacts(tmp_path: Path) -> None:
    input_path, output_path = write_contract_files(tmp_path)
    linked_output = tmp_path / "linked-result.json"
    linked_output.symlink_to(output_path)

    symlinked = validate_pilot_csv_summary(input_path, linked_output)
    missing = validate_pilot_csv_summary(input_path, tmp_path / "missing.json")

    assert symlinked.failures == ("output-not-regular",)
    assert missing.failures == ("output-missing",)
    assert symlinked.disposition is PilotCsvSummaryValidationDisposition.FAIL
    assert missing.disposition is PilotCsvSummaryValidationDisposition.FAIL
