from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.production_negative_slurm_verifier as verifier_module

from src.ambit.production_negative_slurm_verifier import (
    ProductionNegativeSlurmVerifierError,
    verify_delayed_terminal_accounting,
    verify_exhausted_terminal_accounting,
    verify_terminal_source_substitution,
    verify_verified_empty_final_job,
)
from src.ambit.production_slurm_terminal_observer import (
    ProductionSlurmTerminalObserverError,
    observe_production_slurm_terminal,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from tests.ambit.test_production_slurm_terminal_observer import (
    Clock,
    Runner,
    configuration,
)


def _verifier_sha256() -> str:
    return hashlib.sha256(Path(verifier_module.__file__).read_bytes()).hexdigest()


def test_delayed_accounting_requires_retained_nonterminal_then_terminal(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    observed = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("RUNNING", "COMPLETED")),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    verified = verify_delayed_terminal_accounting(
        directory=observed.directory,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_sha256=_verifier_sha256(),
    )

    assert verified.result.cell is (
        NegativeAcceptanceCell.DELAYED_TERMINAL_ACCOUNTING
    )
    assert verified.result.observed_outcome is (
        NegativeAcceptanceOutcome.PUBLISHED_AFTER_TERMINAL_RETRY
    )
    assert verified.result.evidence_sha256 == hashlib.sha256(
        verified.evidence_payload
    ).hexdigest()
    assert json.loads(verified.evidence_payload)["accounting_attempts"] == 2


def test_delayed_accounting_rejects_immediate_terminal_result(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    observed = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("COMPLETED",)),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    with pytest.raises(
        ProductionNegativeSlurmVerifierError,
        match="delayed accounting",
    ):
        verify_delayed_terminal_accounting(
            directory=observed.directory,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_sha256=_verifier_sha256(),
        )


def test_exhaustion_requires_every_attempt_and_failure_record(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path, attempts=2)
    with pytest.raises(ProductionSlurmTerminalObserverError):
        observe_production_slurm_terminal(
            configuration=config,
            runner=Runner(context.ready.subject.job_id, ("RUNNING",)),
            clock=Clock(),
            sleeper=lambda _: None,
        )
    partial = config.destination.with_name(config.destination.name + ".partial")

    verified = verify_exhausted_terminal_accounting(
        directory=partial,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_sha256=_verifier_sha256(),
    )

    assert verified.result.cell is (
        NegativeAcceptanceCell.EXHAUSTED_TERMINAL_ACCOUNTING
    )
    assert verified.result.observed_outcome is (
        NegativeAcceptanceOutcome.PARTIAL_TERMINAL_ACCOUNTING_NOT_OBSERVED
    )
    receipt = json.loads(verified.evidence_payload)
    assert receipt["accounting_attempts"] == 2
    assert len(receipt["attempt_observation_sha256"]) == 2


def test_exhaustion_rejects_missing_attempt(tmp_path: Path) -> None:
    context, config = configuration(tmp_path, attempts=2)
    with pytest.raises(ProductionSlurmTerminalObserverError):
        observe_production_slurm_terminal(
            configuration=config,
            runner=Runner(context.ready.subject.job_id, ("RUNNING",)),
            clock=Clock(),
            sleeper=lambda _: None,
        )
    partial = config.destination.with_name(config.destination.name + ".partial")
    missing = (
        partial
        / "attempts"
        / "normalized"
        / "final-accounting-000001-normalized"
        / "observation.json"
    )
    missing.unlink()

    with pytest.raises(ProductionNegativeSlurmVerifierError):
        verify_exhausted_terminal_accounting(
            directory=partial,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_sha256=_verifier_sha256(),
        )


def test_verified_empty_final_job_requires_semantic_absence(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    observed = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(
            context.ready.subject.job_id,
            ("COMPLETED",),
            final_job_empty=True,
        ),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    verified = verify_verified_empty_final_job(
        directory=observed.directory,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_sha256=_verifier_sha256(),
    )

    assert verified.result.cell is NegativeAcceptanceCell.VERIFIED_EMPTY_FINAL_JOB
    assert verified.result.observed_outcome is (
        NegativeAcceptanceOutcome.CONSISTENT_WITH_EMPTY_FINAL_JOB
    )
    receipt = json.loads(verified.evidence_payload)
    assert receipt["final_job_empty"] is True
    assert len(receipt["final_job_snapshot_sidecar_sha256"]) == 64
    assert len(receipt["final_job_normalization_report_sha256"]) == 64
    assert not observed.directory.joinpath(
        "normalized", "final-job-normalized", "observation.json"
    ).exists()


def test_verified_empty_final_job_rejects_present_job(tmp_path: Path) -> None:
    context, config = configuration(tmp_path)
    observed = observe_production_slurm_terminal(
        configuration=config,
        runner=Runner(context.ready.subject.job_id, ("COMPLETED",)),
        clock=Clock(),
        sleeper=lambda _: None,
    )

    with pytest.raises(
        ProductionNegativeSlurmVerifierError,
        match="final job is not verified empty",
    ):
        verify_verified_empty_final_job(
            directory=observed.directory,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_sha256=_verifier_sha256(),
        )


def test_terminal_source_substitution_requires_retained_unequal_bytes(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    with pytest.raises(ProductionSlurmTerminalObserverError):
        observe_production_slurm_terminal(
            configuration=config,
            runner=Runner(
                context.ready.subject.job_id,
                ("COMPLETED",),
                substitute_after_accounting=config.sacct_path,
            ),
            clock=Clock(),
            sleeper=lambda _: None,
        )
    partial = config.destination.with_name(config.destination.name + ".partial")

    verified = verify_terminal_source_substitution(
        directory=partial,
        source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
        verifier_sha256=_verifier_sha256(),
    )

    assert verified.result.cell is (
        NegativeAcceptanceCell.TERMINAL_SOURCE_SUBSTITUTION
    )
    assert verified.result.observed_outcome is (
        NegativeAcceptanceOutcome.CREATION_REJECTED_SOURCE_CHANGED
    )
    receipt = json.loads(verified.evidence_payload)
    assert receipt["changed_source"] == "sacct"
    assert receipt["expected_sha256"] != receipt["observed_sha256"]


def test_terminal_source_substitution_rejects_equal_retained_bytes(
    tmp_path: Path,
) -> None:
    context, config = configuration(tmp_path)
    with pytest.raises(ProductionSlurmTerminalObserverError):
        observe_production_slurm_terminal(
            configuration=config,
            runner=Runner(
                context.ready.subject.job_id,
                ("COMPLETED",),
                substitute_after_accounting=config.sacct_path,
            ),
            clock=Clock(),
            sleeper=lambda _: None,
        )
    partial = config.destination.with_name(config.destination.name + ".partial")
    before = partial / "failure-source-before.bin"
    after = partial / "failure-source-after.bin"
    after.write_bytes(before.read_bytes())
    failure_path = partial / "failure.json"
    failure = json.loads(failure_path.read_bytes())
    failure["observed_sha256"] = failure["expected_sha256"]
    failure_path.write_bytes(
        (json.dumps(failure, sort_keys=True, separators=(",", ":")) + "\n").encode()
    )

    with pytest.raises(ProductionNegativeSlurmVerifierError):
        verify_terminal_source_substitution(
            directory=partial,
            source=NegativeAcceptanceSource.QUALIFICATION_FIXTURE,
            verifier_sha256=_verifier_sha256(),
        )
