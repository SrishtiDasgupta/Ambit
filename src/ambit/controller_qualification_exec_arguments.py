"""Fixed engineering argv probes; not a workflow policy or invocation parser."""

from __future__ import annotations

from collections import Counter
import os

from .schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02, TrustedSuccessfulExecObservation,
    TrustedSuccessfulExecStatus,
)
from .storage.json_trusted_successful_exec import decode_trusted_successful_exec_stream


def child_argument_vectors() -> tuple[tuple[str, ...], ...]:
    """Eight executions, including both sides of the 1024-byte capture boundary."""
    executable = "/usr/bin/true"
    def sized(total: int) -> tuple[str, ...]:
        return executable, "x" * (total - len(executable.encode()) - 2)
    return ((executable,), (executable, ""), (executable, "argument with spaces"),
            sized(1023), sized(1024), sized(1025), sized(4096), (executable,))


def _expected(vector: tuple[str, ...]) -> tuple[str, int, bytes]:
    raw = b"\0".join(os.fsencode(value) for value in vector) + b"\0"
    return "truncated" if len(raw) > 1024 else "complete", len(raw), raw[:1024]


def assess_arguments(payload: bytes, *, root_pid: int, child_pids: set[int],
                     root_argv: tuple[str, ...]) -> dict[str, object]:
    """Compare known probes after caller verifies native lineage and digest joins.

    Child PIDs come from the replayed fork lineage, never from argv or names.
    This checks byte-vector multiplicity without claiming a child launch order.
    """
    records = decode_trusted_successful_exec_stream(payload)
    if any(record.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_V02 for record in records):
        raise ValueError("argument calibration requires v0.2 evidence")
    observations = [record for record in records if isinstance(record, TrustedSuccessfulExecObservation)]
    terminal = records[-1]
    if terminal.status is not TrustedSuccessfulExecStatus.STOPPED:
        raise ValueError("argument calibration requires a clean stopped stream")
    if (len(child_pids) != 8 or root_pid in child_pids or len(observations) != 9
            or Counter(record.exec_pid for record in observations) != Counter([root_pid, *child_pids])
            or any(record.old_pid != record.exec_pid or record.tgid != record.exec_pid for record in observations)):
        raise ValueError("argument calibration exec membership disagrees")
    root = next(record for record in observations if record.exec_pid == root_pid)
    value = lambda record: (record.argv_status, record.argv_bytes_total, record.argv)
    if value(root) != _expected(root_argv):
        raise ValueError("root argument bytes disagree")
    if Counter(value(record) for record in observations if record.exec_pid in child_pids) != Counter(
            _expected(vector) for vector in child_argument_vectors()):
        raise ValueError("child argument bytes or multiplicity disagree")
    return {"schema_version": "ambit.controller-exec-argument-calibration/v0.1",
            "argument_bytes_qualified": True, "observation_count": len(observations),
            "complete_observations": sum(record.argv_status == "complete" for record in observations),
            "truncated_observations": terminal.argv_truncations,
            "unavailable_observations": terminal.argv_read_failures,
            "scope": "known-post-exec-vectors-and-1024-byte-boundary",
            "nonleader_exec_qualified": False, "read_failure_qualified": False,
            "container_invocation_qualified": False}
