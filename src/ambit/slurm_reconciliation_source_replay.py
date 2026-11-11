"""Reconstruct scheduler evidence from pinned raw snapshots, without invoking Slurm.

The trusted collector owns these sources. A matching derived report alone is not
independent scheduler evidence. This boundary neither establishes collector custody
retroactively nor interprets a cancelled job as proof of which client cancelled it.
"""
from __future__ import annotations

import hashlib
import json
import stat
from pathlib import Path
from typing import Mapping

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _manifest
from .controller_process_projection import _digest
from .schemas.slurm_normalization_report import SlurmNormalizationDisposition
from .schemas.slurm_snapshot import SlurmCommandStatus, SlurmSnapshotRequest
from .slurm_snapshot_collector import SlurmSnapshotCollectorConfiguration, _command, _inspect_payload
from .slurm_channel_capture_run import VerifiedSlurmChannelSource, verify_slurm_reconciliation
from .slurm_reconciliation_artifacts import load_slurm_reconciliation_artifacts, reconcile_slurm_artifacts
from .slurm_snapshot_normalization_run import SLURM_NORMALIZER_IDENTIFIER, SLURM_NORMALIZER_VERSION
from .slurm_snapshot_normalizer import SlurmNormalizationError, normalize_slurm_snapshot
from .storage.json_slurm_normalization import read_slurm_normalization_report, read_slurm_normalized_snapshot
from .storage.json_slurm_snapshot import read_slurm_snapshot_result

SCHEMA = 'ambit.slurm-reconciliation-source-binding/v0.1'
KINDS = ('live-job', 'live-step', 'final-accounting', 'final-job')
_FIELDS = {'schema_version', 'run_id', 'reconciliation', 'reconciliation_tree_sha256', 'snapshots'}
_SNAPSHOT_FIELDS = {'kind', 'raw', 'raw_tree_sha256', 'normalized', 'normalized_tree_sha256'}


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _path(value: object) -> Path:
    if not isinstance(value, str) or '\0' in value:
        raise ValueError('Slurm source path is invalid')
    path = Path(value)
    if not path.is_absolute() or '..' in path.parts or str(path) != value:
        raise ValueError('Slurm source path is invalid')
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise ValueError('Slurm source path contains a symlink')
    return path


def _tree(store: ControllerCaptureStore, path: Path, *, members: set[str]) -> str:
    store._directory(path)
    if {p.name for p in path.iterdir()} != members:
        raise ValueError('Slurm source tree contains missing or unindexed members')
    # Sources have their own 0400/0600 custody, not the capture control-file mode.
    # _manifest checks ownership, link count, type and writable permissions.
    for member in members:
        metadata = (path / member).lstat()
        if (not stat.S_ISREG(metadata.st_mode) or stat.S_IMODE(metadata.st_mode) not in {0o400, 0o600}
                or metadata.st_size > 16 * 1024 * 1024):
            raise ValueError('Slurm source member has unsafe type, mode or size')
    return _sha(_manifest(path, store.trusted_uid))


def _snapshot_trees(store: ControllerCaptureStore, raw: Path, normalized: Path) -> tuple[str, str]:
    members = {'normalization-report.json'}
    if (normalized / 'observation.json').exists() or (normalized / 'observation.json').is_symlink():
        members.add('observation.json')
    return (_tree(store, raw, members={'snapshot.json', 'stdout.json', 'stderr.txt'}),
            _tree(store, normalized, members=members))


def _replay_normalization(raw: Path, normalized: Path) -> None:
    sidecar = read_slurm_snapshot_result(raw / 'snapshot.json')
    request = SlurmSnapshotRequest(snapshot_id=sidecar.snapshot_id, run_id=sidecar.run_id,
        kind=sidecar.kind, cluster_name=sidecar.cluster_name, job_id=sidecar.job_id, step_id=sidecar.step_id)
    executable = Path(sidecar.command_argv[0])
    expected_command = _command(request, SlurmSnapshotCollectorConfiguration(
        scontrol_path=executable, sacct_path=executable, slurm_version=sidecar.slurm_version,
        collector_host=sidecar.collector_host, timeout_seconds=sidecar.timeout_seconds))
    if (sidecar.command_argv != expected_command or sidecar.stdout_relative_path != 'stdout.json'
            or sidecar.stderr_relative_path != 'stderr.txt'):
        raise ValueError('Slurm collector replay command or output selector disagrees')
    counts = (sidecar.payload_disposition, sidecar.record_count, sidecar.match_count,
              sidecar.warning_count, sidecar.error_count)
    if sidecar.command_status is SlurmCommandStatus.SUCCEEDED:
        summary = _inspect_payload((raw / 'stdout.json').read_bytes(), request)
        expected = (summary.disposition, summary.record_count, summary.match_count,
                    summary.warning_count, summary.error_count)
    else:
        expected = (None, 0, 0, 0, 0)
    if counts != expected:
        raise ValueError('Slurm collector replay payload summary disagrees')
    report = read_slurm_normalization_report(normalized / 'normalization-report.json')
    if (report.normalizer_identifier != SLURM_NORMALIZER_IDENTIFIER
            or report.normalizer_version != SLURM_NORMALIZER_VERSION):
        raise ValueError('Slurm normalization implementation is not admitted')
    try:
        observed = normalize_slurm_snapshot(raw, normalized_at_utc=report.started_at_utc)
    except SlurmNormalizationError as exc:
        if (report.disposition is not SlurmNormalizationDisposition.REJECTED
                or report.failure_code != exc.failure.value or report.failure_description != str(exc)):
            raise ValueError('Slurm normalization replay rejection disagrees') from exc
    else:
        if (report.disposition is not SlurmNormalizationDisposition.NORMALIZED
                or observed != read_slurm_normalized_snapshot(normalized / 'observation.json')):
            raise ValueError('Slurm normalization replay content disagrees')


def _derive(store: ControllerCaptureStore, document: dict) -> VerifiedSlurmChannelSource:
    if (not isinstance(document, dict) or set(document) != _FIELDS
            or document['schema_version'] != SCHEMA or not isinstance(document['run_id'], str)
            or not isinstance(document['snapshots'], list) or len(document['snapshots']) != 4):
        raise ValueError('Slurm source binding is invalid')
    reconciliation = _path(document['reconciliation'])
    _digest(document['reconciliation_tree_sha256'])
    marker = _tree(store, reconciliation, members={'reconciliation.json', 'reconciliation-report.json'})
    if marker != document['reconciliation_tree_sha256']:
        raise ValueError('Slurm source tree digest disagrees')
    pairs, trees = {}, {}
    paths = [reconciliation]
    for kind, snapshot in zip(KINDS, document['snapshots']):
        if not isinstance(snapshot, dict) or set(snapshot) != _SNAPSHOT_FIELDS or snapshot['kind'] != kind:
            raise ValueError('Slurm source binding snapshot set disagrees')
        raw, normalized = _path(snapshot['raw']), _path(snapshot['normalized'])
        for path in (raw, normalized):
            if any(path == other or path.is_relative_to(other) or other.is_relative_to(path) for other in paths):
                raise ValueError('Slurm source directories overlap')
            paths.append(path)
        for role in ('raw', 'normalized'):
            _digest(snapshot[role + '_tree_sha256'])
        trees[kind] = _snapshot_trees(store, raw, normalized)
        if trees[kind] != (snapshot['raw_tree_sha256'], snapshot['normalized_tree_sha256']):
            raise ValueError('Slurm source tree digest disagrees')
        _replay_normalization(raw, normalized)
        pairs[kind] = (raw, normalized)
    verified = verify_slurm_reconciliation(reconciliation)
    artifacts = load_slurm_reconciliation_artifacts(run_id=document['run_id'],
        **{kind.replace('-', '_') + '_directories': pair for kind, pair in pairs.items()})
    if (verified.result.run_id != document['run_id']
            or artifacts.references != verified.report.input_references
            or reconcile_slurm_artifacts(artifacts,
                explicit_step_component=verified.report.explicit_step_component) != verified.result):
        raise ValueError('Slurm reconciliation raw-source replay disagrees')
    if (marker != _tree(store, reconciliation, members={'reconciliation.json', 'reconciliation-report.json'})
            or any(trees[kind] != _snapshot_trees(store, *pair) for kind, pair in pairs.items())):
        raise ValueError('Slurm sources changed during replay')
    return verified


def materialize_slurm_source_binding(*, store: ControllerCaptureStore, reconciliation: Path,
        source_pairs: Mapping[str, tuple[Path, Path]], destination: Path) -> str:
    """Bind exactly four trusted raw/normalized pairs after semantic replay.

    This emits one new source-selection file; it never reseals or modifies inputs.
    Its digest is an explicit input to controller scheduler reconciliation.
    """
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    if set(source_pairs) != set(KINDS):
        raise ValueError('Slurm source binding requires exactly four snapshot kinds')
    reconciliation = _path(str(reconciliation))
    tree = _tree(store, reconciliation, members={'reconciliation.json', 'reconciliation-report.json'})
    verified = verify_slurm_reconciliation(reconciliation)
    snapshots = []
    for kind in KINDS:
        raw, normalized = (_path(str(path)) for path in source_pairs[kind])
        raw_digest, normalized_digest = _snapshot_trees(store, raw, normalized)
        snapshots.append({'kind': kind, 'raw': str(raw), 'raw_tree_sha256': raw_digest,
                          'normalized': str(normalized), 'normalized_tree_sha256': normalized_digest})
    document = {'schema_version': SCHEMA, 'run_id': verified.result.run_id,
                'reconciliation': str(reconciliation), 'reconciliation_tree_sha256': tree, 'snapshots': snapshots}
    roots = [reconciliation, *(Path(entry[role]) for entry in snapshots for role in ('raw', 'normalized'))]
    if any(destination.is_relative_to(root) for root in roots):
        raise ValueError('Slurm source binding destination overlaps retained evidence')
    _derive(store, document)
    payload = _canonical(document)
    store._write(destination, payload)
    store._sync_directories(destination.parent)
    return _sha(payload)


def verify_slurm_source_binding(*, store: ControllerCaptureStore, source_binding: Path,
        expected_sha256: str) -> VerifiedSlurmChannelSource:
    """Replay raw normalization, references and reconciliation without writing."""
    _digest(expected_sha256)
    source_binding = _path(str(source_binding))
    store._directory(source_binding.parent)
    payload = store._read(source_binding)
    document = json.loads(payload)
    if _sha(payload) != expected_sha256 or payload != _canonical(document):
        raise ValueError('Slurm source binding digest or canonical encoding disagrees')
    result = _derive(store, document)
    if payload != store._read(source_binding):
        raise ValueError('Slurm source binding changed during replay')
    return result
