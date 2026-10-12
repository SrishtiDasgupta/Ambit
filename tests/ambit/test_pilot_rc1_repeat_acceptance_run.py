from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from src.ambit.pilot_rc1_repeat_acceptance_run import (
    PilotRC1RepeatAcceptanceRunError,
    _extract_validated_archive,
    _verify_preservation,
)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def test_preservation_manifest_requires_complete_exact_coverage(tmp_path: Path) -> None:
    artifact = b"{}\n"
    empty = b""
    (tmp_path / "artifact.json").write_bytes(artifact)
    (tmp_path / "empty.stderr").write_bytes(b"")
    manifest = (
        f"{digest(artifact)}  artifact.json\n"
        f"{digest(empty)}  empty.stderr\n"
    ).encode()
    (tmp_path / "SHA256SUMS").write_bytes(manifest)

    assert _verify_preservation(tmp_path) == digest(manifest)

    (tmp_path / "uncovered.txt").write_text("not covered")
    with pytest.raises(PilotRC1RepeatAcceptanceRunError, match="complete"):
        _verify_preservation(tmp_path)


def test_preservation_manifest_rejects_symlinked_artifact(tmp_path: Path) -> None:
    outside = tmp_path.parent / f"{tmp_path.name}-outside"
    outside.write_text("outside")
    (tmp_path / "artifact").symlink_to(outside)
    (tmp_path / "SHA256SUMS").write_text(f"{digest(b'outside')}  artifact\n")

    with pytest.raises(PilotRC1RepeatAcceptanceRunError, match="disagrees"):
        _verify_preservation(tmp_path)


def archive_with_member(path: Path, name: str, *, symbolic: bool = False) -> None:
    with tarfile.open(path, "w:gz") as archive:
        member = tarfile.TarInfo(name)
        if symbolic:
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            archive.addfile(member)
        else:
            payload = b"evidence\n"
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))


def test_archive_extraction_is_confined_to_expected_root(tmp_path: Path) -> None:
    archive = tmp_path / "safe.tar.gz"
    archive_with_member(archive, "run-001/evidence.json")

    extracted = _extract_validated_archive(archive, "run-001", tmp_path / "out")

    assert extracted == tmp_path / "out/run-001"
    assert (extracted / "evidence.json").read_bytes() == b"evidence\n"


@pytest.mark.parametrize(
    ("name", "symbolic"),
    (("../escape", False), ("wrong-root/file", False), ("run-001/link", True)),
)
def test_archive_extraction_rejects_unsafe_members(
    tmp_path: Path, name: str, symbolic: bool
) -> None:
    archive = tmp_path / "unsafe.tar.gz"
    archive_with_member(archive, name, symbolic=symbolic)

    with pytest.raises(PilotRC1RepeatAcceptanceRunError, match="unsafe"):
        _extract_validated_archive(archive, "run-001", tmp_path / "out")
