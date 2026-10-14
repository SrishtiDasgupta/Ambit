from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".gitlab-ci.yml"


def test_gitlab_ci_covers_portable_python_and_distribution_boundaries() -> None:
    payload = WORKFLOW.read_text(encoding="utf-8")

    assert 'PYTHON_VERSION: ["3.10", "3.11", "3.12"]' in payload
    assert "python -m pytest -q tests/ambit" in payload
    assert "python -m compileall -q src/ambit" in payload
    assert "libjson-c-dev" in payload
    assert "python -m build" in payload
    assert "historical packages entered wheel" in payload
    assert "active src/ambit package is absent from wheel" in payload
