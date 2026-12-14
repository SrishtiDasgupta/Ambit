"""Atomic composition of process scope and Linux task ancestry derivation."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .pilot_process_scope_loader import (
    PilotProcessScopeLoaderError,
    load_verified_pilot_process_evidence,
)
from .pilot_process_scope_normalizer import (
    PilotProcessScopeNormalization,
    PilotProcessScopeNormalizationError,
    normalize_pilot_process_scope,
)
from .pilot_task_ancestry_normalizer import (
    PilotTaskAncestryNormalization,
    PilotTaskAncestryNormalizationError,
    ProcessIdentityKind,
    normalize_pilot_task_ancestry,
)
from .pilot_task_process_projection import (
    PilotTaskProcessProjection,
    PilotTaskProcessProjectionError,
    project_pilot_tasks_and_processes,
)
from .pilot_process_parent_reconciliation import (
    PilotProcessParentReconciliation,
    PilotProcessParentReconciliationError,
    reconcile_pilot_process_parents,
)
from .storage.json_pilot_process_scope_normalization import (
    write_pilot_process_scope_normalization,
)
from .storage.json_pilot_task_ancestry import (
    encode_pilot_task_ancestry,
    write_pilot_task_ancestry,
)
from .storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
    write_pilot_task_process_projection,
)
from .storage.json_pilot_process_parent_reconciliation import (
    write_pilot_process_parent_reconciliation,
)


PILOT_IDENTITY_DERIVATION_MANIFEST_SCHEMA_V01 = (
    "ambit.pilot-identity-derivation-manifest/v0.1"
)
PILOT_IDENTITY_DERIVATION_MANIFEST_SCHEMA_V02 = (
    "ambit.pilot-identity-derivation-manifest/v0.2"
)
PILOT_IDENTITY_DERIVATION_MANIFEST_SCHEMA_V03 = (
    "ambit.pilot-identity-derivation-manifest/v0.3"
)
SCOPE_FILENAME = "process-scope-normalization.json"
ANCESTRY_FILENAME = "task-ancestry.json"
MANIFEST_FILENAME = "identity-derivation-manifest.json"
PROJECTION_FILENAME = "task-process-projection.json"
PARENT_RECONCILIATION_FILENAME = "process-parent-reconciliation.json"


class PilotIdentityDerivationError(RuntimeError):
    """Raised when sealed inputs cannot produce a complete bound derivation."""


@dataclass(frozen=True)
class PilotIdentityDerivation:
    output_directory: Path
    scope: PilotProcessScopeNormalization
    ancestry: PilotTaskAncestryNormalization
    projection: PilotTaskProcessProjection
    parent_reconciliation: PilotProcessParentReconciliation | None = None


def _file_reference(path: Path) -> dict[str, object]:
    payload = path.read_bytes()
    return {
        "name": path.name,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }


def _write_manifest(path: Path, value: dict[str, object]) -> None:
    payload = (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def derive_pilot_identity(
    evidence_root: Path, output_directory: Path
) -> PilotIdentityDerivation:
    """Verify once, derive both views, and atomically publish their binding."""

    destination = Path(output_directory)
    if destination.exists():
        raise FileExistsError(destination)
    if not destination.parent.is_dir():
        raise FileNotFoundError(destination.parent)

    try:
        verified = load_verified_pilot_process_evidence(Path(evidence_root))
        scope = normalize_pilot_process_scope(
            verified.scope_evidence, verified.records
        )
        ancestry = normalize_pilot_task_ancestry(
            boot_id=verified.boot_id,
            records=verified.records,
            scope_normalization=scope,
            verified_anchors=verified.verified_anchors,
            verified_parent_links=verified.verified_parent_links,
        )
        ancestry_sha256 = hashlib.sha256(
            encode_pilot_task_ancestry(ancestry)
        ).hexdigest()
        projection = project_pilot_tasks_and_processes(
            ancestry=ancestry,
            source_task_ancestry_sha256=ancestry_sha256,
        )
        parent_reconciliation = None
        if projection.verified_parent_links:
            projection_sha256 = hashlib.sha256(
                encode_pilot_task_process_projection(projection)
            ).hexdigest()
            parent_reconciliation = reconcile_pilot_process_parents(
                projection=projection,
                source_projection_sha256=projection_sha256,
            )
    except (
        PilotProcessScopeLoaderError,
        PilotProcessScopeNormalizationError,
        PilotTaskAncestryNormalizationError,
        PilotTaskProcessProjectionError,
        PilotProcessParentReconciliationError,
        OSError,
        ValueError,
    ) as exc:
        raise PilotIdentityDerivationError(
            "sealed evidence cannot produce a complete identity derivation"
        ) from exc

    temporary = Path(
        tempfile.mkdtemp(
            dir=destination.parent,
            prefix=f".{destination.name}.",
            suffix=".partial",
        )
    )
    try:
        os.chmod(temporary, 0o700)
        scope_path = temporary / SCOPE_FILENAME
        ancestry_path = temporary / ANCESTRY_FILENAME
        projection_path = temporary / PROJECTION_FILENAME
        write_pilot_process_scope_normalization(scope_path, scope)
        write_pilot_task_ancestry(ancestry_path, ancestry)
        write_pilot_task_process_projection(projection_path, projection)
        artifacts = [
            _file_reference(scope_path),
            _file_reference(ancestry_path),
            _file_reference(projection_path),
        ]
        if parent_reconciliation is not None:
            parent_reconciliation_path = temporary / PARENT_RECONCILIATION_FILENAME
            write_pilot_process_parent_reconciliation(
                parent_reconciliation_path, parent_reconciliation
            )
            artifacts.append(_file_reference(parent_reconciliation_path))
        manifest = {
                "schema_version": (
                    PILOT_IDENTITY_DERIVATION_MANIFEST_SCHEMA_V03
                    if parent_reconciliation is not None
                    else PILOT_IDENTITY_DERIVATION_MANIFEST_SCHEMA_V01
                ),
                "run_id": verified.outcome.run_id,
                "cluster_name": verified.scope_evidence.cluster_name,
                "node_name": verified.scope_evidence.node_name,
                "job_id": verified.outcome.job_id,
                "step_id": verified.outcome.step_id,
                "boot_id": verified.boot_id,
                "source_run_outcome_sha256": verified.run_outcome_sha256,
                "source_process_stream_sha256": scope.process_stream_sha256,
                "verified_anchor_count": sum(
                    item.identity_kind is ProcessIdentityKind.VERIFIED_ANCHOR
                    for item in ancestry.processes
                ),
                "artifacts": artifacts,
            }
        if verified.submit_time is not None:
            manifest["submit_time"] = verified.submit_time
        if ancestry.verified_parent_links:
            manifest["verified_parent_link_count"] = len(
                ancestry.verified_parent_links
            )
        _write_manifest(temporary / MANIFEST_FILENAME, manifest)
        if destination.exists():
            raise FileExistsError(destination)
        os.rename(temporary, destination)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return PilotIdentityDerivation(
        destination, scope, ancestry, projection, parent_reconciliation
    )
