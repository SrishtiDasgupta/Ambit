from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.production_negative_acceptance import (
    evaluate_production_negative_acceptance,
)
from src.ambit.production_negative_acceptance_readiness import (
    NegativeAcceptanceReadinessError,
    adapt_negative_acceptance_to_readiness,
)
from src.ambit.schemas.experiment_readiness import (
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceDisposition,
)
from tests.ambit.test_production_negative_acceptance import plan, results


def _report(*, failed: NegativeAcceptanceCell | None = None):
    return evaluate_production_negative_acceptance(
        plan=plan(),
        plan_sha256="f" * 64,
        results=results(failed=failed),
    )


def test_qualified_campaign_becomes_evidence_bound_g10_pass() -> None:
    report = _report()

    artifact, assessment = adapt_negative_acceptance_to_readiness(
        report=report,
        expected_compatibility_epoch=report.compatibility_epoch,
        artifact_id="production-negative-acceptance",
    )

    assert artifact.schema_version == report.schema_version
    assert assessment.gate is ExperimentReadinessGate.G10_OPERATIONS
    assert assessment.disposition is ExperimentReadinessGateDisposition.PASS
    assert assessment.evidence_artifact_ids == (artifact.artifact_id,)
    assert assessment.blocker_codes == ()


def test_failed_campaign_becomes_g10_blocker_without_hiding_cell() -> None:
    failed = NegativeAcceptanceCell.WORKLOAD_TIMEOUT
    report = _report(failed=failed)

    artifact, assessment = adapt_negative_acceptance_to_readiness(
        report=report,
        expected_compatibility_epoch=report.compatibility_epoch,
        artifact_id="production-negative-acceptance",
    )

    assert assessment.disposition is ExperimentReadinessGateDisposition.BLOCKED
    assert assessment.evidence_artifact_ids == (artifact.artifact_id,)
    assert assessment.blocker_codes == (
        "negative-acceptance-n06-workload-timeout-failed",
    )


def test_adapter_rejects_compatibility_epoch_mismatch() -> None:
    report = _report()

    with pytest.raises(
        NegativeAcceptanceReadinessError,
        match="compatibility epoch",
    ):
        adapt_negative_acceptance_to_readiness(
            report=report,
            expected_compatibility_epoch="compatibility-sha256:" + "b" * 64,
            artifact_id="production-negative-acceptance",
        )


def test_adapter_revalidates_report_invariants() -> None:
    report = _report()

    with pytest.raises(ValueError):
        replace(
            report,
            qualified=False,
            failed_cells=(),
        )


def test_failed_result_fixture_is_explicit() -> None:
    failed = NegativeAcceptanceCell.COLLECTOR_TERMINAL_FAILURE
    observed = results(failed=failed)

    assert next(item for item in observed if item.cell is failed).disposition is (
        NegativeAcceptanceDisposition.FAILED
    )
