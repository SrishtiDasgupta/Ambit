from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.ambit.production_negative_acceptance import (
    evaluate_production_negative_acceptance,
)
from src.ambit.schemas.production_negative_acceptance import (
    EXPECTED_OUTCOME_BY_CELL,
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptancePlan,
    NegativeAcceptanceSource,
    NegativeAcceptanceValidationError,
)


CREATED = datetime(2026, 10, 21, 12, tzinfo=timezone.utc)


def source_for(cell: NegativeAcceptanceCell) -> NegativeAcceptanceSource:
    if cell in {
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING,
        NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB,
    }:
        return NegativeAcceptanceSource.QUALIFICATION_FIXTURE
    if cell in {
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION,
        NegativeAcceptanceCell.MISSING_EVIDENCE,
        NegativeAcceptanceCell.MANIFEST_CONSISTENT_SUBSTITUTION,
    }:
        return NegativeAcceptanceSource.DISPOSABLE_COPY
    return NegativeAcceptanceSource.NATIVE_PLATFORM


def plan() -> NegativeAcceptancePlan:
    return NegativeAcceptancePlan(
        campaign_id="production-negative-acceptance-20261021-001",
        compatibility_epoch="compatibility-sha256:" + "a" * 64,
        platform_class="white-lion",
        created_at_utc=CREATED,
        sources=tuple((cell, source_for(cell)) for cell in NegativeAcceptanceCell),
    )


def results(*, failed: NegativeAcceptanceCell | None = None):
    return tuple(
        NegativeAcceptanceCellResult(
            cell=cell,
            source=source_for(cell),
            observed_outcome=EXPECTED_OUTCOME_BY_CELL[cell],
            evidence_schema_version="ambit.negative-cell-evidence/v0.1",
            evidence_sha256=f"{index:x}" * 64,
            verifier_sha256=f"{(index + 10) % 16:x}" * 64,
            disposition=(
                NegativeAcceptanceDisposition.FAILED
                if cell is failed
                else NegativeAcceptanceDisposition.PASSED
            ),
            reason_code="injected-result-disagrees" if cell is failed else None,
        )
        for index, cell in enumerate(NegativeAcceptanceCell, start=1)
    )


def test_exact_ten_cell_campaign_qualifies() -> None:
    value = evaluate_production_negative_acceptance(
        plan=plan(),
        plan_sha256="f" * 64,
        results=results(),
    )

    assert value.qualified is True
    assert value.passed_cells == tuple(NegativeAcceptanceCell)
    assert value.failed_cells == ()


def test_failed_cell_is_retained_and_blocks_campaign() -> None:
    failed = NegativeAcceptanceCell.WORKLOAD_TIMEOUT
    value = evaluate_production_negative_acceptance(
        plan=plan(),
        plan_sha256="f" * 64,
        results=results(failed=failed),
    )

    assert value.qualified is False
    assert value.failed_cells == (failed,)
    assert failed not in value.passed_cells


def test_plan_requires_every_cell_exactly_once_in_frozen_order() -> None:
    value = plan()
    with pytest.raises(NegativeAcceptanceValidationError, match="exactly once"):
        NegativeAcceptancePlan(
            campaign_id=value.campaign_id,
            compatibility_epoch=value.compatibility_epoch,
            platform_class=value.platform_class,
            created_at_utc=value.created_at_utc,
            sources=value.sources[:-1],
        )


def test_plan_rejects_fixture_for_native_lifecycle_cell() -> None:
    value = plan()
    sources = tuple(
        (item[0], NegativeAcceptanceSource.QUALIFICATION_FIXTURE)
        if item[0] is NegativeAcceptanceCell.WORKLOAD_TIMEOUT
        else item
        for item in value.sources
    )
    with pytest.raises(
        NegativeAcceptanceValidationError,
        match="source is not permitted",
    ):
        NegativeAcceptancePlan(
            campaign_id=value.campaign_id,
            compatibility_epoch=value.compatibility_epoch,
            platform_class=value.platform_class,
            created_at_utc=value.created_at_utc,
            sources=sources,
        )


def test_result_rejects_false_pass_or_wrong_source() -> None:
    cell = NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING
    with pytest.raises(NegativeAcceptanceValidationError, match="passed result"):
        NegativeAcceptanceCellResult(
            cell=cell,
            source=source_for(cell),
            observed_outcome=EXPECTED_OUTCOME_BY_CELL[cell],
            evidence_schema_version="ambit.negative-cell-evidence/v0.1",
            evidence_sha256="a" * 64,
            verifier_sha256="b" * 64,
            disposition=NegativeAcceptanceDisposition.PASSED,
            reason_code="should-not-exist",
        )

    wrong = list(results())
    wrong[0] = NegativeAcceptanceCellResult(
        cell=wrong[0].cell,
        source=NegativeAcceptanceSource.NATIVE_PLATFORM,
        observed_outcome=wrong[0].observed_outcome,
        evidence_schema_version=wrong[0].evidence_schema_version,
        evidence_sha256=wrong[0].evidence_sha256,
        verifier_sha256=wrong[0].verifier_sha256,
        disposition=wrong[0].disposition,
        reason_code=wrong[0].reason_code,
    )
    with pytest.raises(NegativeAcceptanceValidationError, match="source disagrees"):
        evaluate_production_negative_acceptance(
            plan=plan(), plan_sha256="f" * 64, results=tuple(wrong)
        )


def test_evaluator_rejects_missing_or_wrong_outcome() -> None:
    with pytest.raises(NegativeAcceptanceValidationError, match="exactly once"):
        evaluate_production_negative_acceptance(
            plan=plan(), plan_sha256="f" * 64, results=results()[:-1]
        )

    wrong = list(results())
    wrong[0] = NegativeAcceptanceCellResult(
        cell=wrong[0].cell,
        source=wrong[0].source,
        observed_outcome=EXPECTED_OUTCOME_BY_CELL[
            NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING
        ],
        evidence_schema_version=wrong[0].evidence_schema_version,
        evidence_sha256=wrong[0].evidence_sha256,
        verifier_sha256=wrong[0].verifier_sha256,
        disposition=wrong[0].disposition,
        reason_code=wrong[0].reason_code,
    )
    with pytest.raises(NegativeAcceptanceValidationError, match="outcome disagrees"):
        evaluate_production_negative_acceptance(
            plan=plan(), plan_sha256="f" * 64, results=tuple(wrong)
        )

