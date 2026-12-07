from __future__ import annotations

import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "ambit"


def test_distribution_metadata_exposes_only_the_active_ambit_product() -> None:
    metadata = (ROOT / "pyproject.toml").read_text()

    assert 'name = "ambit-hpc"' in metadata
    assert 'requires-python = ">=3.10"' in metadata
    assert 'include = ["src", "src.ambit*"]' in metadata
    assert '"sensors/filesystem/*.c"' in metadata
    assert '"sensors/process_lifecycle/*.c"' in metadata
    dev = metadata.split("dev = [", 1)[1].split("]", 1)[0]
    assert '"PyYAML>=6.0"' in dev
    assert 'historical = [' in metadata


def test_current_assistant_instructions_use_the_ambit_architecture() -> None:
    instructions = (ROOT / "AGENTS.md").read_text()

    assert "the logical job graph" in instructions
    assert "Graph coverage" in instructions
    assert "Active implementation boundary" in instructions
    assert "Do not start a new sensor family until the existing RC1 gates pass" in instructions
    assert "docs/ambit/18_production_readiness.md" in instructions
    assert "docs/ambit/19_schema_compatibility_and_normalization.md" in instructions


def test_documentation_index_contains_phase_zero_authorities() -> None:
    index = (DOCS / "README.md").read_text()

    for name in (
        "18_production_readiness.md",
        "19_schema_compatibility_and_normalization.md",
        "20_repository_and_release_boundaries.md",
        "21_production_foundation_and_recovery.md",
    ):
        assert name in index


def test_phase_zero_decisions_are_explicit() -> None:
    readiness = (DOCS / "18_production_readiness.md").read_text()
    compatibility = (DOCS / "19_schema_compatibility_and_normalization.md").read_text()
    boundary = (DOCS / "20_repository_and_release_boundaries.md").read_text()
    foundation = (DOCS / "21_production_foundation_and_recovery.md").read_text()

    assert "No complete AMBIT experiment epoch is currently experiment-ready" in readiness
    assert "no eighth `ipc` channel" in compatibility
    assert "snapshot and annotation channel" in compatibility
    assert "Existing v0.1 schemas are immutable" in compatibility
    assert "The Python distribution includes only `src.ambit` packages" in boundary
    assert "Recovery is observation before mutation" in foundation


@pytest.mark.environment_dependent
def test_active_ambit_markdown_links_resolve() -> None:
    link_pattern = re.compile(r"\[[^]]*\]\(([^)]+)\)")
    missing: list[str] = []

    for document in sorted(DOCS.glob("*.md")):
        for target in link_pattern.findall(document.read_text()):
            path_text = target.split("#", 1)[0]
            if not path_text or "://" in path_text or path_text.startswith("mailto:"):
                continue
            target_path = (document.parent / path_text).resolve()
            if not target_path.exists():
                missing.append(f"{document.name}: {target}")

    assert missing == []
