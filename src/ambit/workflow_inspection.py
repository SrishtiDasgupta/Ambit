"""Bounded live filesystem inspection; output is controller context, not sensor truth."""

from __future__ import annotations

import base64
import os
import stat
from pathlib import Path

from .schemas.workflow_inspection_request import WorkflowInspectionRequest


def inspect_workflow_path(root: Path, request: WorkflowInspectionRequest) -> dict[str, object]:
    """Inspect relative to a supplied run root, without following descendant symlinks.

    The adapter supplies the root; the controller supplies only a relative path.
    Directory results are a bounded live subset, not an atomic snapshot or a
    pagination cursor. Files are read from one descriptor and may change in use.
    Existing OS permissions apply. No privilege elevation or shell is involved.
    """
    result: dict[str, object] = {
        "schema_version": "ambit.workflow-inspection-result/v0.1",
        "request": request.as_document(),
    }
    descriptors: list[int] = []
    try:
        directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
        current = os.open(root, directory_flags)
        descriptors.append(current)
        parts = request.path.split("/")
        for component in parts[:-1]:
            current = os.open(component, directory_flags, dir_fd=current)
            descriptors.append(current)
        flags = directory_flags if request.operation == "list" else (
            os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
        )
        target = os.open(parts[-1], flags, dir_fd=current)
        descriptors.append(target)
        before = os.fstat(target)
        if request.operation == "list":
            entries: list[str] = []
            truncated = False
            with os.scandir(target) as iterator:
                for entry in iterator:
                    if len(entries) == request.limit:
                        truncated = True
                        break
                    entries.append(entry.name)
            result.update(status="succeeded", entries=sorted(entries), truncated=truncated,
                          ordering="sorted-live-subset")
        elif not stat.S_ISREG(before.st_mode):
            result.update(status="failed", error="not-a-regular-file", errno=None)
        else:
            payload = os.pread(target, request.limit, request.offset)
            after = os.fstat(target)
            changed = (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns
            )
            result.update(
                status="succeeded", content_base64=base64.b64encode(payload).decode("ascii"),
                bytes_returned=len(payload), size_before=before.st_size, size_after=after.st_size,
                truncated=request.offset + len(payload) < after.st_size,
                changed_during_read=changed,
            )
    except OSError as exc:
        result.update(status="failed", error="os-error", errno=exc.errno)
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)
    return result
