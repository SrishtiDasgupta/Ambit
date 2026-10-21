"""Typed bridge from a negative campaign report to the G10 readiness gate."""

from __future__ import annotations

import hashlib
import re

from .schemas.experiment_readiness import (
    ExperimentReadinessArtifact,
    ExperimentReadinessAssessment,
    ExperimentReadinessGate,
    ExperimentReadinessGateDisposition,
)
from .schemas.production_negative_acceptance import (
    NegativeAcceptanceReport,
)
from .storage.json_production_negative_acceptance import (
    encode_negative_acceptance_report,
)


_COMPATIBILITY_EPOCH = re.compile(r"^compatibility-sha256:[0-9a-f]{64}$")


class NegativeAcceptanceReadinessError(ValueError):
    """Raised when a campaign report cannot support the G10 assessment."""


def adapt_negative_acceptance_to_readiness(
    *,
    report: NegativeAcceptanceReport,
    expected_compatibility_epoch: str,
    artifact_id: str,
) -> tuple[ExperimentReadinessArtifact, ExperimentReadinessAssessment]:
    """Bind one exact campaign report to a pass or blocked G10 assessment."""

    if not isinstance(report, NegativeAcceptanceReport):
        raise NegativeAcceptanceReadinessError(
            "negative-acceptance report is invalid"
        )
    if (
        not isinstance(expected_compatibility_epoch, str)
        or _COMPATIBILITY_EPOCH.fullmatch(expected_compatibility_epoch) is None
        or report.compatibility_epoch != expected_compatibility_epoch
    ):
        raise NegativeAcceptanceReadinessError(
            "negative-acceptance compatibility epoch disagrees"
        )
    payload = encode_negative_acceptance_report(report)
    artifact = ExperimentReadinessArtifact(
        artifact_id=artifact_id,
        schema_version=report.schema_version,
        sha256=hashlib.sha256(payload).hexdigest(),
    )
    blockers = tuple(
        sorted(
            f"negative-acceptance-{cell.value}-failed"
            for cell in report.failed_cells
        )
    )
    assessment = ExperimentReadinessAssessment(
        gate=ExperimentReadinessGate.G10_OPERATIONS,
        disposition=(
            ExperimentReadinessGateDisposition.PASS
            if report.qualified
            else ExperimentReadinessGateDisposition.BLOCKED
        ),
        evidence_artifact_ids=(artifact.artifact_id,),
        blocker_codes=blockers,
    )
    return artifact, assessment
