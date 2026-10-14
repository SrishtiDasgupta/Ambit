from __future__ import annotations

import json
from pathlib import Path

from src.ambit.authority_observation_projection_package_cli import main
from tests.ambit.test_authority_observation_projection_package import _inputs
from tests.ambit.test_filesystem_process_binding import TASK_ID
from tests.ambit.test_task_authority import TASK_ID as CONTRACT_TASK_ID


def test_cli_creates_and_verifies_projection(tmp_path: Path, capsys: object) -> None:
    inputs = _inputs(tmp_path, "filesystem")
    destination = tmp_path / "projection"
    assert main(
        [
            "create",
            "filesystem",
            str(inputs["operations"]),
            str(inputs["bindings"]),
            str(destination),
            "--contract-task-id",
            CONTRACT_TASK_ID,
            "--task-vertex-id",
            TASK_ID,
            "--projector",
            str(inputs["projector"]),
        ]
    ) == 0
    output = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert output["verification"] == "pass"
    assert output["observations"] == 1
    assert main(
        [
            "verify",
            str(destination),
            "--projector",
            str(inputs["projector"]),
        ]
    ) == 0
