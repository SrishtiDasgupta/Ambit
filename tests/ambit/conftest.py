"""Deterministic filesystem permissions for portable AMBIT tests."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def deterministic_trusted_fixture_umask() -> Iterator[None]:
    """Keep trusted-file fixtures independent of the invoking login shell."""

    previous = os.umask(0o022)
    try:
        yield
    finally:
        os.umask(previous)
