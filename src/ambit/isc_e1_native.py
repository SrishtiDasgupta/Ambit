"""Bind a live scheduler receipt to a job ID printed by an observed site sbatch."""
from __future__ import annotations

import re
from collections.abc import Iterable

from .isc_e1a_binding import NANOSECOND, SUBMIT_DELAY_LIMIT_NS, argv_fields
from .schemas.trusted_successful_exec import (
    TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1, TrustedSbatchStdout, TrustedSuccessfulExecContext,
    TrustedSuccessfulExecObservation,
)
from .storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

JOB_LINE = re.compile(rb"(?:([1-9][0-9]*)(?:;[A-Za-z0-9._-]+)?|Submitted batch job ([1-9][0-9]*))\n")


def parse_job_id(prefix: bytes, written: int) -> str | None:
    if written != len(prefix) or not 1 <= written <= 64:
        return None
    match = JOB_LINE.fullmatch(prefix)
    return (match[1] or match[2]).decode("ascii") if match else None


def bindings(streams: Iterable[bytes], scheduler_rows: list[dict]) -> list[dict]:
    by_job: dict[str, list[tuple[TrustedSuccessfulExecContext, TrustedSuccessfulExecObservation,
                                 TrustedSbatchStdout]]] = {}
    incomplete = []
    hosts = set()
    for data in streams:
        records = decode_successful_exec_with_stdout(data)
        context, terminal = records[0], records[-1]
        if context.source_host in hosts:
            raise ValueError("duplicate successful-exec host stream")
        hosts.add(context.source_host)
        if context.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1 or terminal.status.value != "stopped":
            incomplete.append(context.source_host)
        executions = {(event.tgid, event.boot_ns): event
                      for event in records if isinstance(event, TrustedSuccessfulExecObservation)}
        for output in records:
            if isinstance(output, TrustedSbatchStdout):
                job = parse_job_id(output.prefix, output.bytes_written)
                if job:
                    by_job.setdefault(job, []).append((context, executions[output.tgid, output.exec_boot_ns], output))
    out = []
    for scheduler in scheduler_rows:
        job = scheduler["job"]
        candidates = by_job.get(job, [])
        row = dict(job=job, candidates=[dict(host=ctx.source_host, sequence=event.sequence)
                                      for ctx, event, _ in candidates], disagreements=[],
                   incomplete_hosts=sorted(incomplete))
        if len(candidates) != 1:
            row.update(verdict="ambiguous" if candidates else "unresolved",
                       reason="multiple native prints of the job ID" if candidates else "no native print of the job ID")
        else:
            context, event, output = candidates[0]
            args = argv_fields(tuple(item.decode("utf-8", "surrogateescape") for item in event.observed_argv)
                               if event.observed_argv is not None else None)
            expected = dict(host=context.source_host, alloc_sid=event.session_id, uid=event.uid)
            if args is not None:
                expected.update(args)
            else:
                row["disagreements"].append("exec arguments unavailable")
            row["disagreements"].extend(key for key, value in expected.items() if scheduler.get(key) != value)
            when = scheduler.get("submit_ns")
            if (event.realtime_min_ns is None or when is None or event.realtime_min_ns >= when + NANOSECOND
                    or event.realtime_max_ns + SUBMIT_DELAY_LIMIT_NS < when):
                row["disagreements"].append("submit_ns")
            verdict = "disagreement" if row["disagreements"] else "unresolved" if incomplete else "unique"
            row.update(verdict=verdict, native_host=context.source_host, native_session_id=event.session_id,
                       native_session_pid_namespace_inode=event.session_pid_namespace_inode,
                       exec_boot_ns=event.boot_ns,
                       native_exec_sequence=event.sequence, native_pid=event.tgid, native_boot_id=context.boot_id,
                       write_boot_ns=output.boot_ns)
        out.append(row)
    return out
