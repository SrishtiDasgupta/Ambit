import json
from pathlib import Path

import pytest

from src.ambit.workflow_agent_result import report


def test_t901_verified_science_survives_provider_failure():
    root=Path("temp/ambit-worker-profiles-traj-t901")
    if not (root/"agent-records.tar.gz").is_file():
        pytest.skip("requires retained T901 qualification evidence")
    result=report(root)
    assert result["verdicts"]["science"]=="pass"
    assert result["verdicts"]["provider"]["state"]=="failed"
    assert "429" in result["verdicts"]["provider"]["error"]
    assert result["verdicts"]["jobs"]=={"14916":"COMPLETED","14917":"COMPLETED"}
