from __future__ import annotations

import shutil
from pathlib import Path

import pytest

import src.ambit.production_negative_interruption_package as interruption_module
import src.ambit.production_sensor_bundle_package as bundle_module
from src.ambit.production_negative_interruption_package import (
    ProductionNegativeInterruptionPackageError,
    materialize_production_negative_interruption_package,
    verify_production_negative_interruption_package,
)
from src.ambit.production_sensor_bundle_package import (
    PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01,
    materialize_production_sensor_bundle_package,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)
from tests.ambit.test_production_sensor_bundle_package import (
    NOW,
    RUN_ID,
    _fake_channel_verifier,
    _sources,
)


def _interrupted_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[tuple[str, Path, Path, Path], ...]:
    monkeypatch.setattr(
        bundle_module, "_verify_channel_source", _fake_channel_verifier
    )
    complete = tmp_path / "complete"
    materialize_production_sensor_bundle_package(
        destination=complete,
        run_id=RUN_ID,
        sources=_sources(tmp_path),
        finished_at_utc=NOW,
    )
    rows = []
    for ordinal, milestone in enumerate(
        PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01, start=1
    ):
        intended = tmp_path / f"interrupted-{ordinal}"
        partial = tmp_path / f".{intended.name}.source.partial"
        shutil.copytree(complete, partial)
        if milestone != "manifest-published":
            (partial / "SHA256SUMS").unlink()
        if milestone in {"controls-copied", "channels-copied"}:
            for name in (
                "bundle-outcome.json",
                "bundle-qualification.json",
                "package-provenance.json",
            ):
                (partial / name).unlink()
        if milestone == "controls-copied":
            shutil.rmtree(partial / "channels")
            (partial / "channels").mkdir(mode=0o700)
        rows.append(
            (milestone, partial, intended, tmp_path / f"redispatch-{ordinal}")
        )
    return tuple(rows)


def _implementations() -> tuple[Path, Path]:
    return (
        Path(bundle_module.__file__).resolve(),
        Path(interruption_module.__file__).resolve(),
    )


def test_materializes_and_replays_all_four_no_resume_milestones(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _interrupted_sources(tmp_path, monkeypatch)
    before = tuple(bundle_module._tree_manifest(row[1]) for row in rows)
    target, verifier = _implementations()
    destination = tmp_path / "n08-package"

    created = materialize_production_negative_interruption_package(
        interrupted_sources=rows,
        target_verifier_path=target,
        verifier_path=verifier,
        destination=destination,
    )
    replayed = verify_production_negative_interruption_package(
        directory=destination,
        target_verifier_path=target,
        verifier_path=verifier,
    )

    assert created == replayed
    assert created.result.cell is NegativeAcceptanceCell.INTERRUPTED_PUBLICATION
    assert created.result.source is NegativeAcceptanceSource.NATIVE_PLATFORM
    assert created.result.observed_outcome is (
        NegativeAcceptanceOutcome.PARTIAL_CLASSIFIED_NO_RESUME
    )
    assert created.result.reason_code is None
    assert tuple(bundle_module._tree_manifest(row[1]) for row in rows) == before
    assert tuple(item.milestone for item in created.inspections) == (
        PRODUCTION_SENSOR_BUNDLE_PUBLICATION_MILESTONES_V01
    )


def test_rejects_used_or_same_redispatch_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = list(_interrupted_sources(tmp_path, monkeypatch))
    milestone, partial, intended, _ = rows[0]
    rows[0] = (milestone, partial, intended, intended)
    target, verifier = _implementations()

    with pytest.raises(
        ProductionNegativeInterruptionPackageError,
        match="redispatch",
    ):
        materialize_production_negative_interruption_package(
            interrupted_sources=tuple(rows),
            target_verifier_path=target,
            verifier_path=verifier,
            destination=tmp_path / "n08-package",
        )


def test_replay_rejects_copied_partial_tampering(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = _interrupted_sources(tmp_path, monkeypatch)
    target, verifier = _implementations()
    destination = tmp_path / "n08-package"
    materialize_production_negative_interruption_package(
        interrupted_sources=rows,
        target_verifier_path=target,
        verifier_path=verifier,
        destination=destination,
    )
    changed = (
        destination
        / "sources"
        / "controls-copied.partial"
        / "controls"
        / "workload-ready.json"
    )
    changed.chmod(0o600)
    changed.write_bytes(changed.read_bytes() + b"changed")

    with pytest.raises(ProductionNegativeInterruptionPackageError):
        verify_production_negative_interruption_package(
            directory=destination,
            target_verifier_path=target,
            verifier_path=verifier,
        )
