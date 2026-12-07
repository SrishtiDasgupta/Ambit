"""Admission from native submitter evidence and an already-admitted scope."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path

from .isc_e1_native import binding_for, submission_witnesses
from .observed_cgroup_scope import decode_scope, scope_path
from .observer_segment_storage import (
    FilesystemArchive, _context, _descriptor, _read, _records, _open,
)
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_record
from .observer_archive_publication import publish_archive_metadata


def decide(job: str, observations: list[tuple[dict, dict]], admitted: dict[str, dict]) -> dict:
    """Derive a single rooted admission edge. Missing proof is a visible rejection."""
    result = dict(job=job, admitted=False, chain=[], flagged=True)
    candidates = [(scope, row) for scope, row in observations if row["candidates"]]
    if job in admitted:
        return dict(result, reason="job-already-admitted")
    if not candidates:
        return dict(result, reason="submitter-scope-unproven")
    if len(candidates) != 1 or len(candidates[0][1]["candidates"]) != 1:
        return dict(result, reason="ambiguous-native-print")
    scope, row = candidates[0]
    result.update(source=scope, binding=row)
    if row["verdict"] == "unresolved":
        return dict(result, reason="submission-evidence-unavailable")
    if row["verdict"] != "unique" or row["job"] != job or row["native_host"] != scope["host"]:
        return dict(result, reason="scheduler-cross-check-disagreement")
    chain = []
    if scope["kind"] == "slurm-job":
        parent = admitted.get(scope["subject"], {})
        if parent.get("admitted") is not True:
            return dict(result, reason="source-job-not-admitted")
        chain = parent["chain"]
        if not chain or chain[-1] != scope["subject"] or len(set(chain)) != len(chain) or job in chain:
            return dict(result, reason="invalid-admission-chain")
    elif scope["kind"] != "controller":
        return dict(result, reason="source-scope-invalid")
    return dict(result, admitted=True, flagged=False, chain=[*chain, job], reason="native-submitter-in-admitted-scope")


def _json(raw: bytes) -> dict:
    return json.loads(raw)


def publish_scope(directory: Path, capture: Path, release: dict, parent: dict | None = None) -> None:
    profile = release["capture_profile"]
    scope = decode_scope(profile["observed_cgroup"])
    if scope["kind"] == "slurm-job" and (
        not parent or parent.get("admitted") is not True or parent["job"] != scope["subject"]
    ):
        raise ValueError("worker scope lacks an admitted submission")
    source = _json(_read(capture / "success/recording-source.json", 0))["source_context"]
    if source["channel"] != "success" or (source["source_host"], source["boot_id"]) != (scope["host"], scope["boot_id"]):
        raise ValueError("storage context disagrees with the trusted capture scope")
    stream = _context(source)
    entry = dict(scope=scope, context=source, archive=profile["storage"]["archive"], parent=parent)
    payload = (json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n").encode()
    publish_archive_metadata(directory / f"{stream}.json", payload, trusted_uid=0)


def read_published(path: Path, uid: int) -> bytes:
    """Read live metadata only after its archive publication lock is available."""
    key = hashlib.sha256(os.fsencode(path.name)).hexdigest()
    lock = _open(path.parent / f".archive-publish-{key}.lock", uid)
    try:
        # A concurrent publisher can briefly have a staging alias to the final name.
        fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return _read(path, uid)
    finally:
        os.close(lock)


class ArchiveAdmission:
    """Evaluate scheduler candidates against committed native success segments."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.streams: dict[str, tuple[int, list]] = {}
        self.admitted: dict[str, dict] = {}

    def _records(self, stream: str, entry: dict) -> list:
        scope = decode_scope(entry["scope"])
        if stream != _context(entry["context"]):
            raise ValueError("admission source registration digest disagrees")
        archive = FilesystemArchive(Path(entry["archive"]), create=False)
        ordinal, records = self.streams.get(stream, (0, []))
        while True:
            directory = archive.root / "streams" / stream / f"{ordinal:020d}"
            try:
                raw = read_published(directory / "commit.json", archive.uid)
            except (FileNotFoundError, BlockingIOError):
                break
            descriptor = _descriptor(_json(raw))
            if (descriptor["stream_id"], descriptor["ordinal"], descriptor["first_record"]) != (
                    stream, ordinal, len(records)):
                raise ValueError("admission stream segment order or identity disagrees")
            archive.verify(descriptor)
            records.extend(decode_trusted_successful_exec_record(raw_record)
                           for raw_record in _records(directory / "payload", descriptor, archive.uid))
            ordinal += 1
        self.streams[stream] = ordinal, records
        if records:
            context = records[0]
            if (context.source_host, context.boot_id, context.target_cgroup_id, context.target_cgroup_path) != (
                    scope["host"], scope["boot_id"], scope["cgroup_id"], scope_path(scope)):
                raise ValueError("native execution context disagrees with admission source registration")
        return records

    def examine(self, scheduler: dict, *, dependency_evidence=None, required_parent: str | None = None) -> dict:
        if scheduler["job"] in self.admitted:
            return self.admitted[scheduler["job"]]
        observations = []
        admitted = {}
        for path in sorted(self.directory.glob("*.json")):
            try:
                entry = _json(read_published(path, 0))
            except (FileNotFoundError, BlockingIOError):
                continue
            scope = entry["scope"]
            if entry["parent"]:
                prior = admitted.setdefault(scope["subject"], entry["parent"])
                if prior != entry["parent"]:
                    raise ValueError("admitted job has conflicting scope registrations")
            witnesses = [proof for job, proof in submission_witnesses(self._records(path.stem, entry))
                         if job == scheduler["job"]]
            evidence = None
            if dependency_evidence is not None and len(witnesses) == 1:
                if scope["kind"] != "slurm-job" or (required_parent and scope["subject"] != required_parent):
                    verdict = binding_for(scheduler, witnesses, allow_wait=True)
                    verdict["verdict"] = "disagreement"
                    verdict["disagreements"].append("continuation issuer")
                    observations.append((scope, verdict))
                    continue
                evidence = dependency_evidence(scope["subject"], scheduler)
            observations.append((scope, binding_for(scheduler, witnesses, allow_wait=True, dependency_evidence=evidence)))
        return decide(scheduler["job"], observations, admitted)

    def remember(self, verdict: dict) -> None:
        if not verdict["admitted"]:
            raise ValueError("cannot register a rejected submission")
        self.admitted[verdict["job"]] = verdict
