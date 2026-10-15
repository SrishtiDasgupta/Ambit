from __future__ import annotations

from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "ansible"
    / "production_seven_channel_holder_v01.sh"
)


def test_holder_is_bounded_to_one_explicit_release_file() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert "set -eu" in text
    assert "while [ ! -f \"$release_path\" ]" in text
    assert "-L \"$release_path\"" in text
    assert "stat -c '%a'" in text
    assert '"$observed" != "$run_id"' in text
    assert "eval " not in text
    assert "rm " not in text
