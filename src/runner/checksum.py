"""SHA-256 checksum utilities for experiment data integrity.

Every raw log file is checksummed immediately after collection.
No raw log file is ever modified — all post-processing creates new derived files.
"""

from __future__ import annotations

import hashlib
from pathlib import Path


def compute_file_checksum(file_path: Path) -> str:
    """Compute SHA-256 hex digest for a file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def append_to_manifest(
    manifest_path: Path,
    file_path: Path,
    checksum: str | None = None,
) -> str:
    """Add a file's checksum to the manifest.

    Args:
        manifest_path: Path to checksums.sha256 file.
        file_path: Path to the file being checksummed.
        checksum: Pre-computed checksum, or None to compute it.

    Returns:
        The checksum string.
    """
    if checksum is None:
        checksum = compute_file_checksum(file_path)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "a") as f:
        f.write(f"{checksum}  {file_path}\n")

    return checksum


def checksum_run_outputs(run_dir: Path, manifest_path: Path) -> dict[str, str]:
    """Checksum all files in a run's output directory.

    Returns dict mapping filename to checksum.
    """
    output_dir = run_dir / "output"
    checksums = {}
    if output_dir.exists():
        for file_path in sorted(output_dir.rglob("*")):
            if file_path.is_file():
                cs = append_to_manifest(manifest_path, file_path)
                checksums[str(file_path)] = cs
    return checksums


def verify_checksum(file_path: Path, expected: str) -> bool:
    """Verify a file matches its expected checksum."""
    actual = compute_file_checksum(file_path)
    return actual == expected
