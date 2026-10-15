from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.ambit.experiment_readiness_package_cli import main
from src.ambit.storage.json_experiment_readiness import (
    encode_experiment_readiness_input,
)
from tests.ambit.test_experiment_readiness_package import _inputs


def test_cli_creates_and_independently_verifies_package(
    tmp_path: Path,
    capsys: object,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    input_path = tmp_path / "readiness-input.json"
    input_path.write_bytes(encode_experiment_readiness_input(value))
    destination = tmp_path / "readiness-package"
    arguments = [
        "create",
        str(input_path),
        str(destination),
        "--input-sha256",
        hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "--evaluator",
        str(evaluator),
    ]
    for source in sources:
        arguments.extend(
            ["--artifact-source", source.artifact_id, str(source.path)]
        )

    assert main(arguments) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["disposition"] == "experiment-ready"
    assert output["verification"] == "pass"
    assert output["evidence_count"] == 10

    assert main(
        ["verify", str(destination), "--evaluator", str(evaluator)]
    ) == 0
    replay = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert replay == output


def test_cli_returns_data_error_for_changed_source(
    tmp_path: Path,
    capsys: object,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    input_path = tmp_path / "readiness-input.json"
    input_path.write_bytes(encode_experiment_readiness_input(value))
    sources[0].path.write_text("changed\n", encoding="utf-8")
    arguments = [
        "create",
        str(input_path),
        str(tmp_path / "readiness-package"),
        "--input-sha256",
        hashlib.sha256(input_path.read_bytes()).hexdigest(),
        "--evaluator",
        str(evaluator),
    ]
    for source in sources:
        arguments.extend(
            ["--artifact-source", source.artifact_id, str(source.path)]
        )

    assert main(arguments) == 65
    assert "digest disagrees" in capsys.readouterr().err  # type: ignore[attr-defined]


def test_cli_rejects_declared_input_digest_disagreement(
    tmp_path: Path,
    capsys: object,
) -> None:
    value, sources, evaluator = _inputs(tmp_path)
    input_path = tmp_path / "readiness-input.json"
    input_path.write_bytes(encode_experiment_readiness_input(value))
    arguments = [
        "create",
        str(input_path),
        str(tmp_path / "readiness-package"),
        "--input-sha256",
        "0" * 64,
        "--evaluator",
        str(evaluator),
    ]
    for source in sources:
        arguments.extend(
            ["--artifact-source", source.artifact_id, str(source.path)]
        )

    assert main(arguments) == 65
    assert "input digest disagrees" in capsys.readouterr().err  # type: ignore[attr-defined]

