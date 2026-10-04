"""Independent validator for the deterministic CSV-summary pilot."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

from .schemas.pilot_csv_summary import (
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT,
    PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256,
    PILOT_CSV_SUMMARY_INPUT,
    PILOT_CSV_SUMMARY_INPUT_SHA256,
    PilotCsvSummaryValidationDisposition,
    PilotCsvSummaryValidationResult,
)


def _read_regular(path: Path, label: str) -> tuple[bytes | None, str | None]:
    value = Path(path)
    try:
        metadata = value.lstat()
    except FileNotFoundError:
        return None, f"{label}-missing"
    except OSError:
        return None, f"{label}-unreadable"
    if not stat.S_ISREG(metadata.st_mode):
        return None, f"{label}-not-regular"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(value, flags)
        with os.fdopen(descriptor, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return None, f"{label}-not-regular"
            return handle.read(4097), None
    except OSError:
        return None, f"{label}-unreadable"


def validate_pilot_csv_summary(
    input_path: Path, output_path: Path
) -> PilotCsvSummaryValidationResult:
    """Check exact task bytes and semantic output without repairing either file."""

    failures: list[str] = []
    input_bytes, input_failure = _read_regular(Path(input_path), "input")
    output_bytes, output_failure = _read_regular(Path(output_path), "output")
    if input_failure:
        failures.append(input_failure)
    if output_failure:
        failures.append(output_failure)

    input_digest = (
        hashlib.sha256(input_bytes).hexdigest() if input_bytes is not None else None
    )
    output_digest = (
        hashlib.sha256(output_bytes).hexdigest() if output_bytes is not None else None
    )
    input_exact = input_bytes == PILOT_CSV_SUMMARY_INPUT
    output_exact = output_bytes == PILOT_CSV_SUMMARY_EXPECTED_OUTPUT
    if input_bytes is not None and not input_exact:
        failures.append("input-bytes-mismatch")
    if output_bytes is not None and not output_exact:
        failures.append("output-bytes-mismatch")

    schema_valid = False
    values_valid = False
    if output_bytes is not None:
        try:
            decoded = json.loads(output_bytes)
        except (UnicodeDecodeError, json.JSONDecodeError):
            failures.append("output-json-invalid")
        else:
            schema_valid = (
                isinstance(decoded, dict)
                and set(decoded)
                == {"input_sha256", "mean", "row_count", "sum"}
                and isinstance(decoded.get("input_sha256"), str)
                and type(decoded.get("mean")) is float
                and type(decoded.get("row_count")) is int
                and type(decoded.get("sum")) is int
            )
            if not schema_valid:
                failures.append("output-schema-invalid")
            else:
                values_valid = decoded == {
                    "input_sha256": PILOT_CSV_SUMMARY_INPUT_SHA256,
                    "mean": 4.0,
                    "row_count": 3,
                    "sum": 12,
                }
                if not values_valid:
                    failures.append("output-values-invalid")

    disposition = (
        PilotCsvSummaryValidationDisposition.PASS
        if not failures
        else PilotCsvSummaryValidationDisposition.FAIL
    )
    result = PilotCsvSummaryValidationResult(
        disposition=disposition,
        failures=tuple(failures),
        input_exact=input_exact,
        output_exact=output_exact,
        schema_valid=schema_valid,
        values_valid=values_valid,
        observed_input_sha256=input_digest,
        observed_output_sha256=output_digest,
    )
    if result.disposition is PilotCsvSummaryValidationDisposition.PASS:
        assert result.observed_input_sha256 == PILOT_CSV_SUMMARY_INPUT_SHA256
        assert result.observed_output_sha256 == (
            PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256
        )
    return result
