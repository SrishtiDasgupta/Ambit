"""Canonical JSON codecs for the production negative-acceptance campaign."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from ..schemas.production_negative_acceptance import (
    NEGATIVE_ACCEPTANCE_PLAN_SCHEMA_V01,
    NEGATIVE_ACCEPTANCE_REPORT_SCHEMA_V01,
    NEGATIVE_ACCEPTANCE_RESULT_SCHEMA_V01,
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptanceOutcome,
    NegativeAcceptancePlan,
    NegativeAcceptanceReport,
    NegativeAcceptanceSource,
    NegativeAcceptanceValidationError,
)


NEGATIVE_ACCEPTANCE_RESULTS_SCHEMA_V01 = (
    "ambit.production-negative-acceptance-results/v0.1"
)


class ProductionNegativeAcceptanceDecodeError(ValueError):
    """Raised when a negative-acceptance document is invalid or noncanonical."""


_PLAN_FIELDS = {
    "schema_version",
    "campaign_id",
    "compatibility_epoch",
    "platform_class",
    "created_at_utc",
    "sources",
}
_SOURCE_FIELDS = {"cell", "source"}
_RESULTS_FIELDS = {"schema_version", "results"}
_RESULT_FIELDS = {
    "schema_version",
    "cell",
    "source",
    "observed_outcome",
    "evidence_schema_version",
    "evidence_sha256",
    "verifier_sha256",
    "disposition",
    "reason_code",
}
_REPORT_FIELDS = {
    "schema_version",
    "campaign_id",
    "compatibility_epoch",
    "plan_sha256",
    "result_count",
    "qualified",
    "passed_cells",
    "failed_cells",
}


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _time(value: datetime) -> str:
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError("created_at_utc")
    parsed = datetime.fromisoformat(value[:-1] + "+00:00")
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("created_at_utc")
    return parsed


def _object(value: object, fields: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("field set")
    return value


def encode_negative_acceptance_plan(value: NegativeAcceptancePlan) -> bytes:
    if not isinstance(value, NegativeAcceptancePlan):
        raise TypeError("value must be NegativeAcceptancePlan")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "campaign_id": value.campaign_id,
            "compatibility_epoch": value.compatibility_epoch,
            "platform_class": value.platform_class,
            "created_at_utc": _time(value.created_at_utc),
            "sources": [
                {"cell": cell.value, "source": source.value}
                for cell, source in value.sources
            ],
        }
    )


def decode_negative_acceptance_plan(payload: bytes) -> NegativeAcceptancePlan:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = _object(json.loads(payload), _PLAN_FIELDS)
        raw_sources = document["sources"]
        if (
            document["schema_version"] != NEGATIVE_ACCEPTANCE_PLAN_SCHEMA_V01
            or not isinstance(raw_sources, list)
        ):
            raise ValueError("plan")
        sources = tuple(
            (
                NegativeAcceptanceCell(item["cell"]),
                NegativeAcceptanceSource(item["source"]),
            )
            for raw_item in raw_sources
            for item in (_object(raw_item, _SOURCE_FIELDS),)
        )
        result = NegativeAcceptancePlan(
            campaign_id=document["campaign_id"],
            compatibility_epoch=document["compatibility_epoch"],
            platform_class=document["platform_class"],
            created_at_utc=_parse_time(document["created_at_utc"]),
            sources=sources,
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        NegativeAcceptanceValidationError,
    ) as exc:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance plan is invalid"
        ) from exc
    if encode_negative_acceptance_plan(result) != payload:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance plan is noncanonical"
        )
    return result


def _result_document(value: NegativeAcceptanceCellResult) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "cell": value.cell.value,
        "source": value.source.value,
        "observed_outcome": value.observed_outcome.value,
        "evidence_schema_version": value.evidence_schema_version,
        "evidence_sha256": value.evidence_sha256,
        "verifier_sha256": value.verifier_sha256,
        "disposition": value.disposition.value,
        "reason_code": value.reason_code,
    }


def encode_negative_acceptance_results(
    value: tuple[NegativeAcceptanceCellResult, ...],
) -> bytes:
    if not isinstance(value, tuple) or any(
        not isinstance(item, NegativeAcceptanceCellResult) for item in value
    ):
        raise TypeError("value must be a tuple of NegativeAcceptanceCellResult")
    return _canonical(
        {
            "schema_version": NEGATIVE_ACCEPTANCE_RESULTS_SCHEMA_V01,
            "results": [_result_document(item) for item in value],
        }
    )


def decode_negative_acceptance_results(
    payload: bytes,
) -> tuple[NegativeAcceptanceCellResult, ...]:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = _object(json.loads(payload), _RESULTS_FIELDS)
        raw_results = document["results"]
        if (
            document["schema_version"] != NEGATIVE_ACCEPTANCE_RESULTS_SCHEMA_V01
            or not isinstance(raw_results, list)
        ):
            raise ValueError("results")
        result = tuple(
            NegativeAcceptanceCellResult(
                cell=NegativeAcceptanceCell(item["cell"]),
                source=NegativeAcceptanceSource(item["source"]),
                observed_outcome=NegativeAcceptanceOutcome(
                    item["observed_outcome"]
                ),
                evidence_schema_version=item["evidence_schema_version"],
                evidence_sha256=item["evidence_sha256"],
                verifier_sha256=item["verifier_sha256"],
                disposition=NegativeAcceptanceDisposition(item["disposition"]),
                reason_code=item["reason_code"],
                schema_version=item["schema_version"],
            )
            for raw_item in raw_results
            for item in (_object(raw_item, _RESULT_FIELDS),)
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        NegativeAcceptanceValidationError,
    ) as exc:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance results are invalid"
        ) from exc
    if encode_negative_acceptance_results(result) != payload:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance results are noncanonical"
        )
    return result


def encode_negative_acceptance_report(value: NegativeAcceptanceReport) -> bytes:
    if not isinstance(value, NegativeAcceptanceReport):
        raise TypeError("value must be NegativeAcceptanceReport")
    return _canonical(
        {
            "schema_version": value.schema_version,
            "campaign_id": value.campaign_id,
            "compatibility_epoch": value.compatibility_epoch,
            "plan_sha256": value.plan_sha256,
            "result_count": value.result_count,
            "qualified": value.qualified,
            "passed_cells": [cell.value for cell in value.passed_cells],
            "failed_cells": [cell.value for cell in value.failed_cells],
        }
    )


def decode_negative_acceptance_report(payload: bytes) -> NegativeAcceptanceReport:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        document = _object(json.loads(payload), _REPORT_FIELDS)
        if (
            document["schema_version"] != NEGATIVE_ACCEPTANCE_REPORT_SCHEMA_V01
            or not isinstance(document["passed_cells"], list)
            or not isinstance(document["failed_cells"], list)
        ):
            raise ValueError("report")
        result = NegativeAcceptanceReport(
            campaign_id=document["campaign_id"],
            compatibility_epoch=document["compatibility_epoch"],
            plan_sha256=document["plan_sha256"],
            result_count=document["result_count"],
            qualified=document["qualified"],
            passed_cells=tuple(
                NegativeAcceptanceCell(item)
                for item in document["passed_cells"]
            ),
            failed_cells=tuple(
                NegativeAcceptanceCell(item)
                for item in document["failed_cells"]
            ),
            schema_version=document["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        NegativeAcceptanceValidationError,
    ) as exc:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance report is invalid"
        ) from exc
    if encode_negative_acceptance_report(result) != payload:
        raise ProductionNegativeAcceptanceDecodeError(
            "production negative-acceptance report is noncanonical"
        )
    return result
