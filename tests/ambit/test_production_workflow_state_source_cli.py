from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.ambit.production_workflow_state_source_cli import main
from tests.ambit.test_production_workflow_state_source import _complete_source


COORDINATOR_SHA256 = "a" * 64


def test_cli_independently_replays_a_sealed_source(
    tmp_path: Path, capsys: object
) -> None:
    source = _complete_source(tmp_path)

    assert main(
        [
            "verify",
            str(source.directory),
            "--coordinator-sha256",
            COORDINATOR_SHA256,
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]

    assert output == {
        "clock_domain_id": source.clock_domain_id,
        "destination": str(source.directory),
        "manifest_sha256": hashlib.sha256(
            (source.directory / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "records": len(source.records),
        "run_id": source.run_id,
        "verification": "pass",
    }


def test_cli_rejects_an_incomplete_source_without_a_traceback(
    tmp_path: Path, capsys: object
) -> None:
    incomplete = tmp_path / "workflow-state-source"
    incomplete.mkdir(mode=0o700)

    assert main(
        [
            "verify",
            str(incomplete),
            "--coordinator-sha256",
            COORDINATOR_SHA256,
        ]
    ) == 65
    assert "ambit-verify-production-workflow-state-source-v01:" in (
        capsys.readouterr().err  # type: ignore[attr-defined]
    )


def test_cli_rejects_a_different_coordinator_digest(
    tmp_path: Path, capsys: object
) -> None:
    source = _complete_source(tmp_path)

    assert main(
        [
            "verify",
            str(source.directory),
            "--coordinator-sha256",
            "b" * 64,
        ]
    ) == 65
    assert "coordinator identity disagrees" in (
        capsys.readouterr().err  # type: ignore[attr-defined]
    )
