"""View-independent evidence rules for staged misses and cross-call file lineage."""
from __future__ import annotations

from collections import defaultdict
from errno import ENOENT
from pathlib import PurePosixPath

# These are Linux capture flags, irrespective of the machine doing the replay.
O_CREAT, O_EXCL, O_TRUNC = 0o100, 0o200, 0o1000
O_DIRECTORY, O_PATH, O_TMPFILE_BIT = 0o200000, 0o10000000, 0o20000000
SOFTWARE_ROOTS = (
    "/dev", "/proc", "/sys", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/usr", "/etc",
    "/run", "/boot", "/opt/ambit", "/opt/ambit-workflow-script-qualification",
)
SOFTWARE_PARTS = {"site-packages", "dist-packages"}
IMAGE_SUFFIXES = {".sif", ".simg", ".sqfs", ".squashfs", ".img"}


def data_path(path: str | None) -> bool:
    if not path:
        return False
    item = PurePosixPath(path)
    return (item.is_absolute() and ".." not in item.parts and item.suffix.lower() not in IMAGE_SUFFIXES
            and not SOFTWARE_PARTS.intersection(item.parts)
            and not any(item.is_relative_to(root) for root in SOFTWARE_ROOTS))


def open_access(flags: int) -> tuple[bool, bool, bool, bool]:
    """Return read access, write access, a regular creation, and a proved mutation."""
    if flags & (O_PATH | O_DIRECTORY | O_TMPFILE_BIT):
        return False, False, False, False
    access = flags & 3
    read, write = access in (0, 2), access in (1, 2)
    created = flags & (O_CREAT | O_EXCL) == (O_CREAT | O_EXCL)
    return read, write, created, created or (write and bool(flags & O_TRUNC))


def staged_miss(opens: list[dict], connects: list[dict]) -> tuple[dict, dict] | None:
    """Find an ENOENT followed by a connect attempt in the same ranked lifetime."""
    keys = ("host", "boot", "job", "step", "rank")
    for opened in sorted(opens, key=lambda row: row["returned_at"]):
        if opened.get("errno") != ENOENT or any(opened.get(key) is None for key in keys):
            continue
        matches = [row for row in connects if all(row.get(key) == opened[key] for key in keys)
                   and opened["returned_at"] < row["at"]]
        if matches:
            return opened, min(matches, key=lambda row: row["at"])
    return None


def _node(row: dict) -> tuple:
    return row.get("host"), row.get("boot")


def _identity(row: dict) -> tuple | None:
    obj = row.get("object_id")
    return (*_node(row), *obj[-3:]) if obj and all(_node(row)) else None


def _earlier(a: dict, b: dict, calls: dict) -> bool:
    left, right = calls[a["call"]], calls[b["call"]]
    clocks = left.get("host"), left.get("boot")
    return (all(clocks) and clocks == (right.get("host"), right.get("boot"))
            and type(left.get("returned_ns")) is int and type(right.get("dispatch_ns")) is int
            and left["returned_ns"] <= right["dispatch_ns"])


def process_lifetime(row: dict) -> tuple | None:
    host, boot = _node(row)
    if host and boot and row.get("pid") and row.get("birth") is not None:
        return host, boot, row["job"], row["pid"], row["birth"]
    return None


def exit_before_submission(writer: dict, exited: dict | None, submission: dict | None) -> bool:
    """Compare a witnessed writer exit to the reading job's bound sbatch exec."""
    lifetime = process_lifetime(writer)
    return bool(lifetime and exited and submission
                and exited["operation"] == "exit" and process_lifetime(exited) == lifetime
                and submission["operation"] == "exec" and submission["filename"] == "/usr/bin/sbatch"
                and _node(submission) == _node(writer)
                and writer["returned_at"] <= exited["at"] < submission["at"])


def file_lineage(operations: list[dict], calls: dict, jobs: dict, *,
                 exit_submissions: dict | None = None, require_identity: bool = True,
                 include_unplaced: bool = False) -> list[dict]:
    """Return co-observed candidates and the evidence missing from each answer."""
    writes_by_identity, writes_by_path = defaultdict(list), defaultdict(list)
    writes_by_handle = defaultdict(list)
    exits = defaultdict(list)
    reads = []
    for row in operations:
        if row.get("operation") == "exit" and (lifetime := process_lifetime(row)):
            exits[lifetime].append(row)
        unplaced = include_unplaced and row.get("job") is not None and not row.get("tree") and row.get("call") is None
        if (row.get("operation") != "open" or not row.get("success") or (row.get("call") not in calls and not unplaced)
                or not data_path(row.get("path")) or
                (row.get("host_path") and not data_path(row["host_path"])) or row.get("regular") is False):
            continue
        if row.get("write"):
            if handle := row.get("nfs_identity"):
                writes_by_handle[handle].append(row)
            if identity := _identity(row):
                writes_by_identity[identity].append(row)
            if path := row.get("resolved_host_path"):
                writes_by_path[path].append(row)
        if row.get("read") and row.get("job"):
            reads.append(row)

    pairs = {}
    for reader in reads:
        identity, path = _identity(reader), reader.get("resolved_host_path")
        indexed = list(writes_by_identity.get(identity, [])) + writes_by_path.get(path, [])
        handle = reader.get("nfs_identity")
        indexed.extend(writes_by_handle.get(handle, ()))
        for writer in indexed:
            unknown_call = writer["call"] is None or reader["call"] is None
            if unknown_call:
                if writer is reader or (_node(writer) == _node(reader) and writer["returned_at"] >= reader["at"]):
                    continue
            elif writer["call"] == reader["call"] or not _earlier(writer, reader, calls):
                continue
            writer_id = _identity(writer)
            writer_handle = writer.get("nfs_identity")
            same_handle = bool(handle and handle == writer_handle)
            if not same_handle and identity and writer_id and _node(writer) == _node(reader) and identity != writer_id:
                continue
            if handle and writer_handle and handle[:-2] == writer_handle[:-2] and not same_handle:
                continue
            same_object = same_handle or (identity is not None and writer_id == identity)
            same_path = bool(path) and writer.get("resolved_host_path") == path
            if same_path and _node(writer) != _node(reader):
                same_path = bool(writer.get("shared_path") and reader.get("shared_path"))
            if not (same_object or same_path):
                continue
            regular = (writer.get("regular") is True and reader.get("regular") is True
                       or same_object and (writer.get("regular") is True or reader.get("regular") is True))
            refs = [writer["evidence"], reader["evidence"]]
            for operation in (writer, reader):
                if same_handle:
                    refs.extend(operation["nfs_evidence"])
                if (witness := operation.get("regular_evidence")) and witness not in refs:
                    refs.append(witness)
            if _node(writer) == _node(reader):
                order = type(reader.get("at")) is int and writer["returned_at"] < reader["at"]
            else:
                parent = jobs.get(writer.get("job"), {})
                child = jobs.get(reader["job"], {})
                order = bool(parent.get("end") and child.get("submit") and parent["end"] < child["submit"]
                             and parent.get("evidence") and child.get("evidence"))
                if order:
                    refs.extend(parent["evidence"] + child["evidence"])
                submission = child.get("submission")
                if (not order and submission and _node(submission) == _node(writer)
                        and writer["returned_at"] < submission["at"]):
                    order = True
                    refs.append(submission["evidence"])
            if not order:
                finished = exits.get(process_lifetime(writer), ())
                submission = (exit_submissions or {}).get(reader["job"], jobs.get(reader["job"], {}).get("submission"))
                if len(finished) == 1 and exit_before_submission(writer, finished[0], submission):
                    order = True
                    refs.extend([finished[0]["evidence"], submission["evidence"]])
            reason = None
            if unknown_call:
                reason = "Unverified process tree for a potential cross-call file dependency"
            elif not regular:
                reason = "Regular-file type unavailable"
            elif not writer.get("mutation"):
                reason = "Writable open without a witnessed creation, truncation or write"
            elif not order:
                reason = "Producer-to-consumer order unavailable"
            elif require_identity and not same_object:
                reason = "Shared path without verified object identity" if _node(writer) != _node(reader) else "Path without verified object identity"
            object_key = path if same_path else identity
            if same_handle and not same_path:
                object_key = ("nfs", *handle)
            key = writer["call"], reader["call"], reader["job"], object_key
            row = dict(unit=[*key[:3], object_key], evidence=refs, reason=reason)
            if key not in pairs or (pairs[key]["reason"] is not None and reason is None):
                pairs[key] = row
    return sorted(pairs.values(), key=lambda row: repr(row["unit"]))
