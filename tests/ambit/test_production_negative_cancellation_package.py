from __future__ import annotations

from pathlib import Path

import pytest

import src.ambit.production_negative_cancellation_verifier as verifier_module
from src.ambit.production_negative_cancellation_package import (
    ProductionNegativeCancellationPackageError,
    materialize_production_negative_cancellation_package,
    verify_production_negative_cancellation_package,
)
from src.ambit.schemas.production_negative_acceptance import (
    NegativeAcceptanceCell,
    NegativeAcceptanceOutcome,
    NegativeAcceptanceSource,
)

from .test_production_negative_cancellation_verifier import _source


def _verifier() -> Path:
    return Path(verifier_module.__file__).resolve()


def _native_source(tmp_path: Path):
    root = tmp_path / "transaction"
    root.mkdir()
    return _source(root)


def test_materializes_and_replays_complete_n05_package(tmp_path: Path) -> None:
    source = _native_source(tmp_path)
    destination = tmp_path / "n05-package"

    created = materialize_production_negative_cancellation_package(
        cancellation_source=source.directory,
        verifier_path=_verifier(),
        destination=destination,
    )
    replayed = verify_production_negative_cancellation_package(
        directory=destination,
        verifier_path=_verifier(),
    )

    assert created == replayed
    assert created.result.cell is NegativeAcceptanceCell.PRE_RELEASE_CANCELLATION
    assert created.result.source is NegativeAcceptanceSource.NATIVE_PLATFORM
    assert created.result.observed_outcome is (
        NegativeAcceptanceOutcome.CANCELLED_BEFORE_RELEASE
    )
    assert created.result.reason_code is None
    assert created.source.evidence == source.evidence
    assert (destination / "SHA256SUMS").is_file()


def test_replay_rejects_copied_source_tampering(tmp_path: Path) -> None:
    source = _native_source(tmp_path)
    destination = tmp_path / "n05-package"
    materialize_production_negative_cancellation_package(
        cancellation_source=source.directory,
        verifier_path=_verifier(),
        destination=destination,
    )
    target = destination / "source" / "scancel.stdout"
    target.chmod(0o600)
    target.write_bytes(b"changed\n")

    with pytest.raises(ProductionNegativeCancellationPackageError):
        verify_production_negative_cancellation_package(
            directory=destination,
            verifier_path=_verifier(),
        )


def test_replay_rejects_changed_loaded_verifier(tmp_path: Path) -> None:
    source = _native_source(tmp_path)
    destination = tmp_path / "n05-package"
    materialize_production_negative_cancellation_package(
        cancellation_source=source.directory,
        verifier_path=_verifier(),
        destination=destination,
    )
    changed = tmp_path / "changed-verifier.py"
    changed.write_bytes(_verifier().read_bytes() + b"\n# changed\n")

    with pytest.raises(
        ProductionNegativeCancellationPackageError,
        match="loaded implementation",
    ):
        verify_production_negative_cancellation_package(
            directory=destination,
            verifier_path=changed,
        )


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    source = _native_source(tmp_path)
    destination = tmp_path / "n05-package"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_production_negative_cancellation_package(
            cancellation_source=source.directory,
            verifier_path=_verifier(),
            destination=destination,
        )
    destination.rmdir()
    destination.with_name(destination.name + ".partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_production_negative_cancellation_package(
            cancellation_source=source.directory,
            verifier_path=_verifier(),
            destination=destination,
        )
