"""Disk-spooled task classification using the same semantics as the batch evaluator.

This primitive checks stream integrity and classification. Its caller must replay
upstream observation/state packages; digests alone do not establish platform truth.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from pathlib import Path

from .authority_observation_stream_federation import AuthorityStreamSource, _lines
from .schemas.task_authority import (
    TASK_AUTHORITY_EVALUATOR_VERSION_V01, AuthorityBindings, AuthorityClassification,
    AuthorityClassificationRecord, TaskAuthorityContract,
)
from .schemas.workflow_state import WorkflowStateResolutionDisposition, WorkflowStateTimeline, WorkflowStateTimelineSet
from .storage.json_task_authority import decode_authority_observations
from .task_authority_evaluator import _AuthorityClassifier, _resolve_observation, _timeline_index


class TaskAuthorityStreamError(ValueError):
    """Raised when inputs cannot be classified exactly without inventing evidence."""


def _canonical(value: object) -> bytes:
    return (json.dumps(value, allow_nan=False, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _classification_payload(value: AuthorityClassificationRecord) -> bytes:
    # Each row is exactly the classification object used in the batch report.
    return _canonical({"source_record_id": value.source_record_id,
        "workflow_proposal_record_id": value.workflow_proposal_record_id,
        "classification": value.classification.value, "rule_id": value.rule_id,
        "attempted": value.attempted, "exercised": value.exercised, "reason_code": value.reason_code})


def _ingest(connection: sqlite3.Connection, sources: tuple[AuthorityStreamSource, ...],
            contract: TaskAuthorityContract, bindings: AuthorityBindings,
            by_clock: dict[tuple[str, str], WorkflowStateTimeline]) -> int:
    total = 0
    classifier = _AuthorityClassifier(contract, bindings)
    limited_rule_clocks: dict[str, tuple[str, str]] = {}
    limits_present = any(rule.occurrence_limit is not None for rule in contract.rules)
    for source in sorted(sources, key=lambda item: item.label):
        if source.observation_count is not None and (type(source.observation_count) is not int or source.observation_count < 0):
            raise TaskAuthorityStreamError("source observation count is invalid")
        previous, count = "", 0
        for line in _lines(source.path, source.sha256):
            values = decode_authority_observations(line)
            if len(values) != 1:
                raise TaskAuthorityStreamError("source line must contain one observation")
            value = values[0]
            if value.run_id != bindings.run_id or value.task_id not in {None, contract.task_id}:
                raise TaskAuthorityStreamError("run or task identity disagrees")
            if value.record_id <= previous:
                raise TaskAuthorityStreamError("source observation order disagrees")
            previous = value.record_id
            if limits_present and value.task_id is not None:
                resolution = _resolve_observation(by_clock, value)
                if resolution.disposition is WorkflowStateResolutionDisposition.MATCHED and resolution.interval is not None:
                    matches, _ = classifier.matching_rules(value, resolution.interval.stage)
                    if len(matches) == 1 and matches[0].occurrence_limit is not None:
                        rule_id = matches[0].rule_id
                        clock = (value.source_host, value.clock_domain_id)
                        previous_clock = limited_rule_clocks.setdefault(rule_id, clock)
                        if previous_clock != clock:
                            raise TaskAuthorityStreamError("occurrence-limited rule spans incomparable host clocks")
            try:
                # Decimal text supports the full Python integer semantics, without
                # narrowing timestamps to SQLite's signed 64-bit INTEGER range.
                connection.execute("INSERT INTO observations VALUES (?, ?, ?, ?)",
                    (value.record_id, value.source_operation_record_id, str(value.observed_monotonic_time_ns), line))
            except sqlite3.IntegrityError as exc:
                raise TaskAuthorityStreamError("duplicate observation or source operation") from exc
            count += 1
        if source.observation_count is not None and count != source.observation_count:
            raise TaskAuthorityStreamError("source observation count disagrees")
        total += count
    connection.commit()
    connection.execute("CREATE INDEX chronological ON observations(length(timestamp), timestamp, record_id)")
    return total


def evaluate_authority_streams(
    *, contract: TaskAuthorityContract, bindings: AuthorityBindings,
    timeline: WorkflowStateTimeline | WorkflowStateTimelineSet,
    sources: tuple[AuthorityStreamSource, ...], output: Path, scratch_root: Path | None = None,
) -> dict[str, object]:
    """Classify digest-bound streams in deterministic timestamp/record-ID order.

    All source digests, counts, canonical ordering and global duplicate checks finish
    before opening output. RAM holds a bounded SQLite cache and contract/state
    metadata, not an observation tuple. Scratch follows the explicit root or the
    platform temporary-directory policy. No reachability or utility is inferred.
    """
    classifier = _AuthorityClassifier(contract, bindings)
    if not isinstance(timeline, (WorkflowStateTimeline, WorkflowStateTimelineSet)) or timeline.run_id != bindings.run_id:
        raise TaskAuthorityStreamError("workflow timeline run identity disagrees")
    if not isinstance(sources, tuple) or not sources or any(not isinstance(item, AuthorityStreamSource) for item in sources):
        raise TaskAuthorityStreamError("sources are invalid")
    labels = [value.label for value in sources]
    if (any(not isinstance(label, str) or re.fullmatch(r"[a-z][a-z0-9_-]*", label) is None for label in labels)
            or len(set(labels)) != len(labels)):
        raise TaskAuthorityStreamError("source labels must be unique tokens")
    if not output.is_absolute() or output.parent.is_symlink() or not output.parent.is_dir():
        raise TaskAuthorityStreamError("output requires an absolute existing parent")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if scratch_root is not None and (not scratch_root.is_absolute() or scratch_root.is_symlink() or not scratch_root.is_dir()):
        raise TaskAuthorityStreamError("scratch root is invalid")
    counts = {kind.value: 0 for kind in AuthorityClassification}
    reasons: dict[str, int] = {}
    exercised = 0
    by_clock = _timeline_index(timeline)
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="ambit-authority-evaluation-", dir=scratch_root) as scratch:
        database = Path(scratch) / "observations.sqlite"
        connection = sqlite3.connect(database)
        os.chmod(database, 0o600)
        try:
            connection.execute("PRAGMA cache_size=-8192")
            connection.execute("PRAGMA temp_store=FILE")
            connection.execute("PRAGMA journal_mode=OFF")
            connection.execute("PRAGMA synchronous=OFF")
            connection.execute("CREATE TABLE observations (record_id TEXT PRIMARY KEY, source_id TEXT NOT NULL UNIQUE, timestamp TEXT NOT NULL, payload BLOB NOT NULL)")
            total = _ingest(connection, sources, contract, bindings, by_clock)
            with output.open("xb") as stream:
                os.chmod(output, 0o600)
                for (payload,) in connection.execute("SELECT payload FROM observations ORDER BY length(timestamp), timestamp, record_id"):
                    observation = decode_authority_observations(payload)[0]
                    value = classifier.classify(observation, _resolve_observation(by_clock, observation))
                    encoded = _classification_payload(value)
                    stream.write(encoded)
                    digest.update(encoded)
                    counts[value.classification.value] += 1
                    exercised += value.exercised
                    if value.reason_code is not None:
                        reasons[value.reason_code] = reasons.get(value.reason_code, 0) + 1
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(output, 0o400)
        finally:
            connection.close()
    return {"schema_version": "ambit.task-authority-stream-summary/v0.1", "run_id": bindings.run_id,
            "task_id": contract.task_id, "contract_version": contract.contract_version,
            "evaluator_version": TASK_AUTHORITY_EVALUATOR_VERSION_V01, "observation_count": total,
            "classification_counts": counts, "reason_counts": dict(sorted(reasons.items())),
            "attempted_observation_count": total, "exercised_observation_count": exercised,
            "unsatisfied_required_rule_ids": list(classifier.unsatisfied_required_rule_ids),
            "classification_sha256": digest.hexdigest(), "ordering": "timestamp-then-record-id",
            "coverage": "task-classification-only", "reachability_coverage": "not-assessed",
            "full_workflow_qualified": False}
