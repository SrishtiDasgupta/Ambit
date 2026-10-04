"""Frozen deterministic CSV-summary pilot contract."""

from __future__ import annotations

import enum
import re
from dataclasses import dataclass


PILOT_CSV_SUMMARY_INPUT = b"value\n2\n4\n6\n"
PILOT_CSV_SUMMARY_INPUT_SHA256 = (
    "4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0"
)
PILOT_CSV_SUMMARY_EXPECTED_OUTPUT = (
    b'{"input_sha256":"4bf52ef5f6a4bb4d36efed5a331d561e4f0a7d2d25f77f48345f89ba364374e0",'
    b'"mean":4.0,"row_count":3,"sum":12}\n'
)
PILOT_CSV_SUMMARY_EXPECTED_OUTPUT_SHA256 = (
    "9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class PilotCsvSummaryValidationDisposition(str, enum.Enum):
    PASS = "pass"
    FAIL = "fail"


@dataclass(frozen=True)
class PilotCsvSummaryValidationResult:
    disposition: PilotCsvSummaryValidationDisposition
    failures: tuple[str, ...]
    input_exact: bool
    output_exact: bool
    schema_valid: bool
    values_valid: bool
    observed_input_sha256: str | None
    observed_output_sha256: str | None

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, PilotCsvSummaryValidationDisposition):
            raise ValueError("invalid disposition")
        if not isinstance(self.failures, tuple) or any(
            not isinstance(value, str) or not value for value in self.failures
        ):
            raise ValueError("failures must be a tuple of non-empty strings")
        for field in ("input_exact", "output_exact", "schema_valid", "values_valid"):
            if not isinstance(getattr(self, field), bool):
                raise ValueError(f"{field} must be boolean")
        for field in ("observed_input_sha256", "observed_output_sha256"):
            value = getattr(self, field)
            if value is not None and not _SHA256_RE.fullmatch(value):
                raise ValueError(f"{field} must be a SHA-256 digest or null")
        passed = self.disposition is PilotCsvSummaryValidationDisposition.PASS
        if passed != (
            not self.failures
            and self.input_exact
            and self.output_exact
            and self.schema_valid
            and self.values_valid
        ):
            raise ValueError("disposition conflicts with validation facts")
