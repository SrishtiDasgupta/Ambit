from __future__ import annotations

from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "production_seven_channel_holder_v01.sh"
)


def test_holder_creates_one_user_step_with_an_explicit_bridge_record() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert "set -eu" in text
    assert "/usr/bin/srun" in text
    assert "--nodes=1" in text
    assert "--ntasks=1" in text
    assert "--exact" in text
    assert "--overlap" in text
    assert "/usr/bin/python3.10" in text
    assert "src.ambit.production_slurm_step_holder_cli" in text
    assert '"$ready_path"' in text
    assert '"$release_path"' in text
    assert "eval " not in text
    assert "rm " not in text
