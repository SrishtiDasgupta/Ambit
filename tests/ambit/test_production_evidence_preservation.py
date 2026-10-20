from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.production_evidence_preservation import (
    PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01,
    ProductionEvidencePreservationError,
    verify_production_evidence_preservation,
)


RUN_ID = "process-network-production-001"
KIND = "process-network-qualification"


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _seal_source(
    source: Path,
    manifest_name: str = "SHA256SUMS",
    *,
    relative_prefix: str = "./",
) -> None:
    files = sorted(path for path in source.rglob("*") if path.is_file())
    (source / manifest_name).write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  "
            f"{relative_prefix}{path.relative_to(source)}\n"
            for path in files
        ),
        encoding="ascii",
    )


def _package(
    root: Path,
    *,
    unsafe_link: bool = False,
    uncovered: bool = False,
    source_manifest_name: str = "SHA256SUMS",
    reverse_source_manifest: bool = False,
    source_relative_prefix: str = "./",
) -> Path:
    source = root.parent / RUN_ID
    source.mkdir()
    (source / "qualification-result.json").write_bytes(b'{"result":"pass"}\n')
    nested = source / "process-channel"
    nested.mkdir()
    (nested / "process.jsonl").write_bytes(b"evidence\n")
    _seal_source(
        source,
        source_manifest_name,
        relative_prefix=source_relative_prefix,
    )
    if reverse_source_manifest:
        manifest = source / source_manifest_name
        manifest.write_text(
            "\n".join(reversed(manifest.read_text(encoding="ascii").splitlines()))
            + "\n",
            encoding="ascii",
        )
    root.mkdir()
    archive_path = root / f"{RUN_ID}.tar.gz"
    with tarfile.open(archive_path, "w:gz") as archive:
        archive.add(source, arcname=RUN_ID)
        if unsafe_link:
            member = tarfile.TarInfo(f"{RUN_ID}/unsafe")
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            archive.addfile(member)
        if uncovered:
            payload = b"uncovered"
            member = tarfile.TarInfo(f"{RUN_ID}/uncovered")
            member.size = len(payload)
            archive.addfile(member, io.BytesIO(payload))
    source_digest = hashlib.sha256(
        (source / source_manifest_name).read_bytes()
    ).hexdigest()
    archive_digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    provenance = _canonical(
        {
            "schema_version": PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01,
            "evidence_kind": KIND,
            "run_id": RUN_ID,
            "node_name": "white-lion-node3",
            "source_manifest_sha256": source_digest,
            "archive_sha256": archive_digest,
            "python_sha256": "a" * 64,
            "verifier_sha256": "b" * 64,
        }
    )
    (root / "provenance.json").write_bytes(provenance)
    artifacts = sorted((archive_path, root / "provenance.json"), key=lambda item: item.name)
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.name}\n"
            for path in artifacts
        ),
        encoding="ascii",
    )
    return root


def test_generic_preservation_verifies_every_archived_source_file(
    tmp_path: Path,
) -> None:
    result = verify_production_evidence_preservation(
        _package(tmp_path / "preservation"), KIND, RUN_ID
    )

    assert result.node_name == "white-lion-node3"
    assert result.archived_files == 2


def test_generic_preservation_accepts_legacy_root_source_manifest(
    tmp_path: Path,
) -> None:
    result = verify_production_evidence_preservation(
        _package(
            tmp_path / "preservation",
            source_manifest_name="SHA256SUMS.root",
        ),
        KIND,
        RUN_ID,
    )

    assert result.archived_files == 2


def test_generic_preservation_accepts_producer_owned_source_manifest_order(
    tmp_path: Path,
) -> None:
    result = verify_production_evidence_preservation(
        _package(
            tmp_path / "preservation",
            reverse_source_manifest=True,
        ),
        KIND,
        RUN_ID,
    )

    assert result.archived_files == 2


def test_generic_preservation_accepts_canonical_unprefixed_source_paths(
    tmp_path: Path,
) -> None:
    result = verify_production_evidence_preservation(
        _package(
            tmp_path / "preservation",
            source_relative_prefix="",
        ),
        KIND,
        RUN_ID,
    )

    assert result.archived_files == 2


def test_generic_preservation_requires_sorted_outer_manifest(tmp_path: Path) -> None:
    root = _package(tmp_path / "preservation")
    manifest = root / "SHA256SUMS"
    manifest.write_text(
        "\n".join(reversed(manifest.read_text(encoding="ascii").splitlines()))
        + "\n",
        encoding="ascii",
    )

    with pytest.raises(ProductionEvidencePreservationError, match="manifest"):
        verify_production_evidence_preservation(root, KIND, RUN_ID)


def test_generic_preservation_rejects_outer_tampering(tmp_path: Path) -> None:
    root = _package(tmp_path / "preservation")
    with (root / "provenance.json").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(ProductionEvidencePreservationError, match="checksum"):
        verify_production_evidence_preservation(root, KIND, RUN_ID)


@pytest.mark.parametrize("unsafe_link,uncovered", [(True, False), (False, True)])
def test_generic_preservation_rejects_unsafe_or_uncovered_members(
    tmp_path: Path,
    unsafe_link: bool,
    uncovered: bool,
) -> None:
    root = _package(
        tmp_path / "preservation",
        unsafe_link=unsafe_link,
        uncovered=uncovered,
    )

    with pytest.raises(ProductionEvidencePreservationError, match="unsafe|cover"):
        verify_production_evidence_preservation(root, KIND, RUN_ID)
