"""Independent aggregation of a complete filesystem qualification campaign."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .schemas.filesystem_sensor_qualification import (
    FilesystemQualificationCampaignOutcome,
    FilesystemQualificationDisposition,
    FilesystemQualificationResultBinding,
    build_filesystem_qualification_matrix,
    qualify_filesystem_matrix,
)
from .storage.json_filesystem_sensor_qualification import (
    encode_filesystem_qualification_cell,
    read_filesystem_qualification_cell,
    read_filesystem_qualification_result,
    write_filesystem_qualification_campaign_outcome,
)


class FilesystemQualificationCampaignError(RuntimeError):
    """Raised when retained campaign evidence cannot prove qualification."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_cell_manifest(directory: Path) -> None:
    manifest = directory / "SHA256SUMS"
    if manifest.is_symlink() or not manifest.is_file():
        raise FilesystemQualificationCampaignError(
            f"{directory.name} has no regular checksum manifest"
        )
    expected_files = {
        path.name
        for path in directory.iterdir()
        if path.name != "SHA256SUMS" and path.is_file() and not path.is_symlink()
    }
    if any(path.is_symlink() or not path.is_file() for path in directory.iterdir()):
        raise FilesystemQualificationCampaignError(
            f"{directory.name} contains an unsafe evidence entry"
        )
    declared: dict[str, str] = {}
    try:
        lines = manifest.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeError) as exc:
        raise FilesystemQualificationCampaignError(
            f"{directory.name} checksum manifest cannot be read"
        ) from exc
    for line in lines:
        parts = line.split("  ", 1)
        if (
            len(parts) != 2
            or len(parts[0]) != 64
            or any(character not in "0123456789abcdef" for character in parts[0])
            or not parts[1]
            or "/" in parts[1]
            or parts[1] in declared
        ):
            raise FilesystemQualificationCampaignError(
                f"{directory.name} checksum manifest is invalid"
            )
        declared[parts[1]] = parts[0]
    if set(declared) != expected_files:
        raise FilesystemQualificationCampaignError(
            f"{directory.name} checksum manifest is incomplete"
        )
    for name, digest in declared.items():
        if _sha256(directory / name) != digest:
            raise FilesystemQualificationCampaignError(
                f"{directory.name}/{name} checksum disagrees"
            )


def materialize_filesystem_qualification_campaign_outcome(
    *,
    campaign_root: Path,
    campaign_id: str,
    node_name: str,
    destination: Path,
) -> FilesystemQualificationCampaignOutcome:
    """Verify every sealed cell and write one canonical campaign outcome."""

    if destination.parent != campaign_root or destination.name != "campaign-outcome.json":
        raise FilesystemQualificationCampaignError(
            "campaign outcome must use the fixed name inside campaign_root"
        )
    outcome = verify_filesystem_qualification_campaign(
        campaign_root=campaign_root,
        campaign_id=campaign_id,
        node_name=node_name,
    )
    write_filesystem_qualification_campaign_outcome(destination, outcome)
    return outcome


def verify_filesystem_qualification_campaign(
    *,
    campaign_root: Path,
    campaign_id: str,
    node_name: str,
) -> FilesystemQualificationCampaignOutcome:
    """Read and verify every sealed cell without publishing or changing evidence."""

    if campaign_root.is_symlink() or not campaign_root.is_dir():
        raise FilesystemQualificationCampaignError(
            "campaign_root must be a real directory"
        )
    matrix = build_filesystem_qualification_matrix()
    results = []
    bindings = []
    for expected in matrix:
        directory = campaign_root / expected.cell_id
        if directory.is_symlink() or not directory.is_dir():
            raise FilesystemQualificationCampaignError(
                f"missing real cell evidence directory: {expected.cell_id}"
            )
        _verify_cell_manifest(directory)
        observed_cell = read_filesystem_qualification_cell(directory / "cell.json")
        if observed_cell != expected:
            raise FilesystemQualificationCampaignError(
                f"{expected.cell_id} does not equal the frozen matrix entry"
            )
        result_path = directory / "qualification-result.json"
        result = read_filesystem_qualification_result(result_path)
        results.append(result)
        bindings.append(
            FilesystemQualificationResultBinding(
                cell_id=expected.cell_id,
                result_sha256=_sha256(result_path),
            )
        )
    expected_directories = {item.cell_id for item in matrix}
    observed_directories = {
        path.name for path in campaign_root.iterdir() if path.is_dir()
    }
    if observed_directories != expected_directories:
        raise FilesystemQualificationCampaignError(
            "campaign contains missing or unexpected cell directories"
        )
    failures = qualify_filesystem_matrix(matrix, tuple(results))
    matrix_sha256 = hashlib.sha256(
        b"".join(encode_filesystem_qualification_cell(item) for item in matrix)
    ).hexdigest()
    return FilesystemQualificationCampaignOutcome(
        campaign_id=campaign_id,
        node_name=node_name,
        matrix_sha256=matrix_sha256,
        result_bindings=tuple(bindings),
        disposition=(
            FilesystemQualificationDisposition.PASS
            if not failures
            else FilesystemQualificationDisposition.FAIL
        ),
        failures=failures,
    )
