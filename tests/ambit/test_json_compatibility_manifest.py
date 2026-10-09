from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.storage.json_compatibility_manifest import (
    CompatibilityManifestAlreadyExistsError,
    CompatibilityManifestDecodeError,
    read_compatibility_manifest,
    write_compatibility_manifest,
)
from tests.ambit.test_compatibility_manifest import manifest


def test_round_trip_is_canonical_private_and_write_once(tmp_path: Path) -> None:
    path = tmp_path / "compatibility-manifest.json"
    value = manifest()

    write_compatibility_manifest(path, value)

    assert read_compatibility_manifest(path) == value
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_bytes().endswith(b"\n")
    decoded = json.loads(path.read_text())
    assert decoded["compatibility_epoch_id"] == value.compatibility_epoch_id
    assert [item["channel"] for item in decoded["channels"]] == sorted(
        item.value for item in value.channel_by_name
    )
    with pytest.raises(CompatibilityManifestAlreadyExistsError):
        write_compatibility_manifest(path, value)


def test_reader_rejects_noncanonical_bytes(tmp_path: Path) -> None:
    path = tmp_path / "compatibility-manifest.json"
    write_compatibility_manifest(path, manifest())
    decoded = json.loads(path.read_text())
    path.chmod(0o600)
    path.write_text(json.dumps(decoded, indent=2) + "\n")

    with pytest.raises(CompatibilityManifestDecodeError, match="canonical"):
        read_compatibility_manifest(path)


def test_reader_rejects_changed_epoch_identity(tmp_path: Path) -> None:
    path = tmp_path / "compatibility-manifest.json"
    write_compatibility_manifest(path, manifest())
    decoded = json.loads(path.read_text())
    decoded["compatibility_epoch_id"] = "compatibility-sha256:" + "0" * 64
    path.write_text(
        json.dumps(decoded, sort_keys=True, separators=(",", ":")) + "\n"
    )

    with pytest.raises(CompatibilityManifestDecodeError, match="epoch"):
        read_compatibility_manifest(path)


def test_reader_rejects_symlink(tmp_path: Path) -> None:
    real = tmp_path / "real.json"
    link = tmp_path / "link.json"
    write_compatibility_manifest(real, manifest())
    link.symlink_to(real)

    with pytest.raises(CompatibilityManifestDecodeError, match="regular file"):
        read_compatibility_manifest(link)
