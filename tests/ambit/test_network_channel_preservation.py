from __future__ import annotations

import hashlib
import io
import tarfile
from pathlib import Path

import pytest

from src.ambit.network_channel_preservation import (
    NetworkChannelPreservationError,
    verify_network_channel_preservation,
)


RUN_ID = "network-channel-lifecycle-001"


def seal_source(source: Path) -> None:
    files = sorted(path for path in source.rglob("*") if path.is_file())
    (source / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.relative_to(source)}\n"
            for path in files
        ),
        encoding="ascii",
    )


def seal_preservation(
    root: Path, *, unsafe_link: bool = False, uncovered: bool = False
) -> Path:
    source = root.parent / RUN_ID
    source.mkdir()
    (source / "result.json").write_bytes(b'{"result":"pass"}\n')
    nested = source / "cell"
    nested.mkdir()
    (nested / "evidence.bin").write_bytes(b"evidence")
    seal_source(source)
    root.mkdir()
    archive_path = root / f"{RUN_ID}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(source, arcname=RUN_ID)
        if unsafe_link:
            member = tarfile.TarInfo(f"{RUN_ID}/unsafe-link")
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            archive.addfile(member)
        if uncovered:
            payload = b"uncovered"
            member = tarfile.TarInfo(f"{RUN_ID}/uncovered.bin")
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
    archive_digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    source_digest = hashlib.sha256((source / "SHA256SUMS").read_bytes()).hexdigest()
    provenance = root / "provenance.txt"
    provenance.write_text(
        "schema=ambit.network-channel-preservation/v0.1\n"
        "kind=lifecycle\n"
        f"run_id={RUN_ID}\n"
        "node=white-lion-node3\n"
        f"source_sha256sums_sha256={source_digest}\n"
        f"archive_sha256={archive_digest}\n"
        f"python_sha256={'a' * 64}\n",
        encoding="ascii",
    )
    members = sorted((archive_path, provenance), key=lambda path: path.name)
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.name}\n"
            for path in members
        ),
        encoding="ascii",
    )
    return root


def test_preservation_verifies_outer_and_every_archived_source_file(tmp_path: Path) -> None:
    root = seal_preservation(tmp_path / "preservation")

    result = verify_network_channel_preservation(root, "lifecycle", RUN_ID)

    assert result.node_name == "white-lion-node3"
    assert result.archived_files == 2


def test_preservation_rejects_outer_tampering(tmp_path: Path) -> None:
    root = seal_preservation(tmp_path / "preservation")
    with (root / "provenance.txt").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(NetworkChannelPreservationError, match="checksum"):
        verify_network_channel_preservation(root, "lifecycle", RUN_ID)


def test_preservation_rejects_unsafe_archive_members(tmp_path: Path) -> None:
    root = seal_preservation(tmp_path / "preservation", unsafe_link=True)

    with pytest.raises(NetworkChannelPreservationError, match="unsafe|unsupported"):
        verify_network_channel_preservation(root, "lifecycle", RUN_ID)


def test_preservation_rejects_uncovered_archived_file(tmp_path: Path) -> None:
    root = seal_preservation(tmp_path / "preservation", uncovered=True)

    with pytest.raises(NetworkChannelPreservationError, match="does not cover"):
        verify_network_channel_preservation(root, "lifecycle", RUN_ID)
