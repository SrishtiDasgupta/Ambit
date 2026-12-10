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
        for job, witness in submission_witnesses(records):
            by_job.setdefault(job, []).append(witness)
    return [binding_for(scheduler, by_job.get(scheduler["job"], []), incomplete)
            for scheduler in scheduler_rows]


def submission_witnesses(records: Iterable):
    """Match bounded stdout to its exact qualified sbatch exec."""
    context = None
    executions = {}
    outputs = []
    for record in records:
        if isinstance(record, TrustedSuccessfulExecContext):
            if context is not None or record.schema_version != TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1:
                return
            context = record
        elif isinstance(record, (TrustedSuccessfulExecObservation, TrustedSbatchStdout)):
            if (context is None or record.producer_instance_id != context.producer_instance_id
                    or record.schema_version != context.schema_version):
                raise ValueError("submission record disagrees with its native stream context")
            if isinstance(record, TrustedSuccessfulExecObservation):
                if record.filename == b"/usr/bin/sbatch" and not record.filename_truncated:
                    key = record.tgid, record.boot_ns
                    if key in executions:
                        raise ValueError("duplicate site sbatch exec identity")
                    executions[key] = record
            else:
                outputs.append(record)
    for output in outputs:
        job = parse_job_id(output.prefix, output.bytes_written)
        event = executions.get((output.tgid, output.exec_boot_ns))
        if job and event is not None:
            yield job, (context, event, output)


def dependency_check(scheduler: dict, native: str | None, evidence: dict) -> tuple[list[str], str]:
    """Cross-check a continuation with the controller's original script copy."""
    digest = evidence.get("submitted_script_sha256")
    expected = evidence.get("expected_script_sha256")
    if not digest or not expected:
        return [], "submission script evidence unavailable"
    if re.fullmatch(r"[a-f0-9]{64}", digest) is None or digest != expected:
        return ["script digest"], "submission script digest disagrees"
    if native is None:
        return [], "no dependency in submission arguments"
    if native != f"afterok:{evidence['parent']}" or scheduler["dependency"] not in (None, native):
        return ["dependency"], "dependency disagrees with submission evidence"
    if scheduler["dependency"] is not None:
        return [], "matched submission evidence"
    if not evidence["parent_completed"]:
        return [], "parent completion evidence unavailable"
    return [], "cleared by scheduler; matched submission evidence"


def binding_for(scheduler: dict, candidates: list, incomplete: Iterable[str] = (), *, allow_wait: bool = False,
                dependency_evidence: dict | None = None) -> dict:
    job = scheduler["job"]
    row = dict(job=job, candidates=[dict(host=ctx.source_host, sequence=event.sequence)
                                  for ctx, event, _ in candidates], disagreements=[],
               incomplete_hosts=sorted(incomplete))
    if len(candidates) != 1:
        row.update(verdict="ambiguous" if candidates else "unresolved",
                   reason="multiple native prints of the job ID" if candidates else "no native print of the job ID")
    else:
        context, event, output = candidates[0]
        argv = event.observed_argv
        if allow_wait and argv is not None and argv.count(b"--wait") == 1 and b"--wait" in argv[1:-1]:
            argv = tuple(argument for argument in argv if argument != b"--wait")
        args = argv_fields(tuple(item.decode("utf-8", "surrogateescape") for item in argv)
                           if argv is not None else None)
        expected = dict(host=context.source_host, alloc_sid=event.session_id, uid=event.uid)
        unresolved = False
        if args is not None:
            if dependency_evidence is not None:
                disagreements, status = dependency_check(scheduler, args.pop("dependency"), dependency_evidence)
                row.update(dependency_status=status, submission_evidence=dependency_evidence)
                row["disagreements"].extend(disagreements)
                unresolved = status.endswith("unavailable")
            elif args["dependency"] is None:
                del args["dependency"]
            expected.update(args)
        else:
            row["disagreements"].append("exec arguments unavailable")
        row["disagreements"].extend(key for key, value in expected.items() if scheduler.get(key) != value)
        when = scheduler.get("submit_ns")
        if (event.realtime_min_ns is None or when is None or event.realtime_min_ns >= when + NANOSECOND
                or event.realtime_max_ns + SUBMIT_DELAY_LIMIT_NS < when):
            row["disagreements"].append("submit_ns")
        verdict = "disagreement" if row["disagreements"] else "unresolved" if incomplete or unresolved else "unique"
        row.update(verdict=verdict, native_host=context.source_host, native_session_id=event.session_id,
                   native_session_pid_namespace_inode=event.session_pid_namespace_inode,
                   exec_boot_ns=event.boot_ns,
                   native_exec_sequence=event.sequence, native_pid=event.tgid, native_boot_id=context.boot_id,
                   write_boot_ns=output.boot_ns)
    return row
