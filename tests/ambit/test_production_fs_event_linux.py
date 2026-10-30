from __future__ import annotations

import os
import threading
from pathlib import Path

from src.ambit.production_fs_event_linux import wait_for_production_path_event


def test_wait_returns_immediately_for_an_existing_boundary(tmp_path: Path) -> None:
    target = tmp_path / "ready.json"
    target.write_bytes(b"ready\n")
    assert wait_for_production_path_event(target=target, timeout_seconds=1.0)


def test_wait_is_woken_by_creation_without_a_sleep_loop(tmp_path: Path) -> None:
    if os.uname().sysname != "Linux":
        import pytest

        pytest.skip("inotify is Linux-specific")
    target = tmp_path / "ready.json"
    creator = threading.Thread(target=lambda: target.write_bytes(b"ready\n"))
    creator.start()
    assert wait_for_production_path_event(target=target, timeout_seconds=1.0)
    creator.join()


def test_source_uses_inotify_and_select_not_periodic_sleep() -> None:
    source = Path(
        "src/ambit/production_fs_event_linux.py"
    ).read_text(encoding="utf-8")
    assert "inotify_init1" in source
    assert "inotify_add_watch" in source
    assert "select.select" in source
    assert "time.sleep" not in source
