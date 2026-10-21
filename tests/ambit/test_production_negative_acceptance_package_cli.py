from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.ambit.production_negative_acceptance_package_cli import main
from src.ambit.storage.json_production_negative_acceptance import (
    encode_negative_acceptance_plan,
    encode_negative_acceptance_results,
)
from tests.ambit.test_production_negative_acceptance import plan
from tests.ambit.test_production_negative_acceptance_package import _inputs


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def test_cli_creates_and_verifies_negative_campaign(
    tmp_path: Path,
    capsys,
) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    plan_payload = encode_negative_acceptance_plan(plan())
    results_payload = encode_negative_acceptance_results(observed)
    plan_path = tmp_path / "plan.json"
    results_path = tmp_path / "results.json"
    plan_path.write_bytes(plan_payload)
    results_path.write_bytes(results_payload)
    destination = tmp_path / "negative-package"
    evidence_arguments = [
        argument
        for source in sources
        for argument in (
            "--evidence-source",
            source.cell.value,
            str(source.path),
        )
    ]
    verifier_arguments = [
        argument
        for source in verifiers
        for argument in (
            "--verifier-source",
            source.cell.value,
            str(source.path),
        )
    ]

    assert main(
        [
            "create",
            str(plan_path),
            str(results_path),
            str(destination),
            "--plan-sha256",
            _digest(plan_payload),
            "--results-sha256",
            _digest(results_payload),
            "--evaluator",
            str(evaluator),
            *evidence_arguments,
            *verifier_arguments,
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["qualified"] is True
    assert created["result_count"] == 10
    assert created["verification"] == "pass"

    assert main(
        [
            "verify",
            str(destination),
            "--evaluator",
            str(evaluator),
        ]
    ) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified == created


def test_cli_rejects_wrong_declared_plan_digest(
    tmp_path: Path,
    capsys,
) -> None:
    observed, sources, verifiers, evaluator = _inputs(tmp_path)
    plan_path = tmp_path / "plan.json"
    results_path = tmp_path / "results.json"
    plan_path.write_bytes(encode_negative_acceptance_plan(plan()))
    results_payload = encode_negative_acceptance_results(observed)
    results_path.write_bytes(results_payload)

    assert main(
        [
            "create",
            str(plan_path),
            str(results_path),
            str(tmp_path / "negative-package"),
            "--plan-sha256",
            "0" * 64,
            "--results-sha256",
            _digest(results_payload),
            "--evaluator",
            str(evaluator),
            *[
                argument
                for source in sources
                for argument in (
                    "--evidence-source",
                    source.cell.value,
                    str(source.path),
                )
            ],
            *[
                argument
                for source in verifiers
                for argument in (
                    "--verifier-source",
                    source.cell.value,
                    str(source.path),
                )
            ],
        ]
    ) == 65
    assert "plan digest disagrees" in capsys.readouterr().err
