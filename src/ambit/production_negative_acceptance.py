"""Fail-closed evaluation of the frozen production negative campaign."""

from __future__ import annotations

from .schemas.production_negative_acceptance import (
    EXPECTED_OUTCOME_BY_CELL,
    NegativeAcceptanceCell,
    NegativeAcceptanceCellResult,
    NegativeAcceptanceDisposition,
    NegativeAcceptancePlan,
    NegativeAcceptanceReport,
    NegativeAcceptanceValidationError,
)


def evaluate_production_negative_acceptance(
    *,
    plan: NegativeAcceptancePlan,
    plan_sha256: str,
    results: tuple[NegativeAcceptanceCellResult, ...],
) -> NegativeAcceptanceReport:
    """Evaluate exactly ten source-bound cells without hiding failures."""

    if not isinstance(plan, NegativeAcceptancePlan):
        raise NegativeAcceptanceValidationError(
            "plan must be a NegativeAcceptancePlan"
        )
    cells = tuple(NegativeAcceptanceCell)
    if (
        not isinstance(results, tuple)
        or any(not isinstance(item, NegativeAcceptanceCellResult) for item in results)
        or tuple(item.cell for item in results) != cells
    ):
        raise NegativeAcceptanceValidationError(
            "every negative result must occur exactly once in frozen order"
        )
    planned_sources = dict(plan.sources)
    for result in results:
        if result.source is not planned_sources[result.cell]:
            raise NegativeAcceptanceValidationError(
                f"{result.cell.value} result source disagrees with plan"
            )
        if result.observed_outcome is not EXPECTED_OUTCOME_BY_CELL[result.cell]:
            raise NegativeAcceptanceValidationError(
                f"{result.cell.value} observed outcome disagrees with plan"
            )
    passed = tuple(
        item.cell
        for item in results
        if item.disposition is NegativeAcceptanceDisposition.PASSED
    )
    failed = tuple(
        item.cell
        for item in results
        if item.disposition is NegativeAcceptanceDisposition.FAILED
    )
    return NegativeAcceptanceReport(
        campaign_id=plan.campaign_id,
        compatibility_epoch=plan.compatibility_epoch,
        plan_sha256=plan_sha256,
        result_count=len(results),
        qualified=not failed,
        passed_cells=passed,
        failed_cells=failed,
    )

