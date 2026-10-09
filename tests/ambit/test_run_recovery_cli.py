from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from tests.ambit.test_evidence_package_verifier import materialize_package


def test_recovery_cli_reports_safe_next_action(tmp_path: Path) -> None:
    materialize_package(tmp_path)

    result = subprocess.run(
        [sys.executable, "-m", "src.ambit.run_recovery_cli", str(tmp_path)],
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    decoded = json.loads(result.stdout)
    assert decoded["phase"] == "outcome-sealed"
    assert decoded["next_action"] == "verify"


def test_recovery_cli_flags_retained_partial_evidence(tmp_path: Path) -> None:
    (tmp_path / "collector.partial").write_text("retained")

    result = subprocess.run(
        [sys.executable, "-m", "src.ambit.run_recovery_cli", str(tmp_path)],
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 2
    assert json.loads(result.stdout)["phase"] == "interrupted"
