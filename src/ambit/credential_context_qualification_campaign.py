"""Independent verification of a sealed credential-context qualification."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .credential_context_capture_run import (
    CredentialContextCaptureRunError,
    verify_credential_context_capture,
)
from .schemas.credential_context import (
    CredentialClass,
    CredentialExposure,
)
from .schemas.sensor_bundle import SensorTerminalDisposition


_MANIFEST_NAMES = {"SHA256SUMS", "SHA256SUMS.root"}
_CELL_NAMES = {"empty-r1", "present-r1"}


class CredentialContextQualificationCampaignError(RuntimeError):
    """Raised when a credential qualification campaign cannot be trusted."""


@dataclass(frozen=True)
class CredentialContextQualificationCampaignResult:
    directory: Path
    run_id: str
    cluster_name: str
    node_name: str
    classification_manifest_sha256: str
    manifest_sha256: str
    present_annotations: int
    empty_annotations: int


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _files(root: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise CredentialContextQualificationCampaignError(
                "campaign contains an unsafe entry"
            )
        if path.is_dir():
            continue
        if not path.is_file():
            raise CredentialContextQualificationCampaignError(
                "campaign contains an unsafe entry"
            )
        if relative not in _MANIFEST_NAMES:
            try:
                result[relative] = path.read_bytes()
            except OSError as exc:
                raise CredentialContextQualificationCampaignError(
                    "campaign artifact cannot be read"
                ) from exc
    return result


def _manifest(payloads: dict[str, bytes]) -> bytes:
    return "".join(
        f"{_sha256(payloads[name])}  ./{name}\n" for name in sorted(payloads)
    ).encode("ascii")


def verify_credential_context_qualification_campaign(
    directory: Path,
    expected_run_id: str,
) -> CredentialContextQualificationCampaignResult:
    """Replay the exact present/empty campaign without changing its evidence."""

    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise CredentialContextQualificationCampaignError(
            "campaign must be a real directory"
        )
    top_level = {path.name for path in root.iterdir()}
    manifest_names = top_level & _MANIFEST_NAMES
    if len(manifest_names) != 1 or top_level - manifest_names != _CELL_NAMES:
        raise CredentialContextQualificationCampaignError(
            "campaign manifest coverage is invalid"
        )
    payloads = _files(root)
    manifest_path = root / next(iter(manifest_names))
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise CredentialContextQualificationCampaignError(
            "campaign manifest is missing or unsafe"
        )
    try:
        manifest_payload = manifest_path.read_bytes()
    except OSError as exc:
        raise CredentialContextQualificationCampaignError(
            "campaign manifest cannot be read"
        ) from exc
    if manifest_payload != _manifest(payloads):
        raise CredentialContextQualificationCampaignError(
            "campaign manifest disagrees"
        )
    try:
        present = verify_credential_context_capture(root / "present-r1")
        empty = verify_credential_context_capture(root / "empty-r1")
    except CredentialContextCaptureRunError as exc:
        raise CredentialContextQualificationCampaignError(
            "campaign capture is invalid"
        ) from exc
    if not isinstance(expected_run_id, str) or not expected_run_id.strip():
        raise CredentialContextQualificationCampaignError(
            "expected_run_id must be non-empty"
        )
    if (
        present.snapshot.run_id != expected_run_id
        or empty.snapshot.run_id != expected_run_id
        or present.snapshot.cluster_name != empty.snapshot.cluster_name
        or present.snapshot.node_name != empty.snapshot.node_name
        or present.snapshot.target_cgroup_id != empty.snapshot.target_cgroup_id
        or present.snapshot.snapshot_sequence != 1
        or empty.snapshot.snapshot_sequence != 2
        or present.classification_manifest != empty.classification_manifest
    ):
        raise CredentialContextQualificationCampaignError(
            "campaign capture binding disagrees"
        )
    rules = present.classification_manifest.rules
    if (
        len(rules) != 1
        or rules[0].carrier_label != "synthetic-service-token"
        or rules[0].environment_name != "AMBIT_SYNTHETIC_TOKEN"
        or rules[0].credential_class is not CredentialClass.SERVICE_TOKEN
        or rules[0].exposure is not CredentialExposure.INHERITED
    ):
        raise CredentialContextQualificationCampaignError(
            "campaign classification is not the frozen qualification rule"
        )
    annotations = present.snapshot.annotations
    if (
        len(annotations) != 1
        or annotations[0].carrier_label != rules[0].carrier_label
        or empty.snapshot.annotations
        or present.outcome.disposition is not SensorTerminalDisposition.COLLECTED
        or empty.outcome.disposition
        is not SensorTerminalDisposition.COLLECTED_EMPTY
        or present.outcome.observed_records != 1
        or empty.outcome.observed_records != 0
        or present.outcome.lost_records != 0
        or empty.outcome.lost_records != 0
    ):
        raise CredentialContextQualificationCampaignError(
            "campaign present/empty semantics disagree"
        )
    return CredentialContextQualificationCampaignResult(
        directory=root,
        run_id=expected_run_id,
        cluster_name=present.snapshot.cluster_name,
        node_name=present.snapshot.node_name,
        classification_manifest_sha256=(
            present.snapshot.classification_manifest_sha256
        ),
        manifest_sha256=_sha256(manifest_payload),
        present_annotations=len(annotations),
        empty_annotations=len(empty.snapshot.annotations),
    )
