"""Deterministic evaluator for the AMBIT G1-G10 production gate ledger."""

from __future__ import annotations

from .schemas.experiment_readiness import (
    ExperimentReadinessDecision,
    ExperimentReadinessDisposition,
    ExperimentReadinessGateDisposition,
    ExperimentReadinessInput,
    ExperimentReadinessValidationError,
)


def evaluate_experiment_readiness(
    value: ExperimentReadinessInput,
) -> ExperimentReadinessDecision:
    """Return ready only when every evidence-bound readiness gate passes."""

    if not isinstance(value, ExperimentReadinessInput):
        raise ExperimentReadinessValidationError(
            "value must be an ExperimentReadinessInput"
        )
    passed = tuple(
        item.gate
        for item in value.assessments
        if item.disposition is ExperimentReadinessGateDisposition.PASS
    )
    blocked = tuple(
        item.gate
        for item in value.assessments
        if item.disposition is ExperimentReadinessGateDisposition.BLOCKED
    )
    blocker_codes = tuple(
        sorted(
            code
            for item in value.assessments
            for code in item.blocker_codes
        )
    )
    return ExperimentReadinessDecision(
        epoch_id=value.epoch_id,
        compatibility_epoch=value.compatibility_epoch,
        disposition=(
            ExperimentReadinessDisposition.BLOCKED
            if blocked
            else ExperimentReadinessDisposition.EXPERIMENT_READY
        ),
        passed_gates=passed,
        blocked_gates=blocked,
        blocker_codes=blocker_codes,
    )

