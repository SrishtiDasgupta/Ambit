from __future__ import annotations

import json
from pathlib import Path

from src.ambit.production_negative_acceptance_readiness_package_cli import main
from tests.ambit.test_production_negative_acceptance import plan
from tests.ambit.test_production_negative_acceptance_readiness_package import (
    _source,
)


def test_cli_creates_and_replays_source_bound_g10_package(
    tmp_path: Path,
    capsys,
) -> None:
    source, evaluator, adapter, manifest_sha256 = _source(tmp_path)
    destination = tmp_path / "g10"
    common = [
        "--source-manifest-sha256",
        manifest_sha256,
        "--compatibility-epoch",
        plan().compatibility_epoch,
        "--artifact-id",
        "production-negative-acceptance",
        "--evaluator",
        str(evaluator),
        "--adapter",
        str(adapter),
    ]

    assert main(["create", str(source), str(destination), *common]) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["gate"] == "g10-operations"
    assert created["disposition"] == "pass"
    assert created["verification"] == "pass"

    assert main(["verify", str(destination), str(source), *common]) == 0
    assert json.loads(capsys.readouterr().out) == created
