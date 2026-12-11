from dataclasses import replace
import pytest

from src.ambit.isc_e1_native import bindings, parse_job_id
from src.ambit.schemas.trusted_successful_exec import TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1, TrustedSbatchStdout
from src.ambit.storage.json_trusted_successful_exec import (
    TrustedSuccessfulExecCodecError,
    decode_successful_exec_with_stdout,
    decode_trusted_successful_exec_record,
    encode_trusted_successful_exec_record,
    encode_trusted_successful_exec_stream,
)
from tests.ambit.test_trusted_successful_exec import _sources


def test_stream_sequence_is_independent_of_timestamp_order():
    _, (context, original, terminal) = _sources()
    earlier = replace(original, sequence=2, boot_ns=original.boot_ns - 1)
    end = replace(terminal, kernel_events_observed=2, ring_events_submitted=2,
                  userspace_events_received=2, observations_written=2)

    def payload(*records):
        return b"".join(encode_trusted_successful_exec_record(record) for record in records)

    assert decode_successful_exec_with_stdout(payload(context, original, earlier, end)) == (
        context, original, earlier, end,
    )
    with pytest.raises(TrustedSuccessfulExecCodecError, match="accounting disagrees"):
        decode_successful_exec_with_stdout(payload(context, original, replace(earlier, sequence=3), end))


@pytest.mark.parametrize(("payload", "written", "expected"), [
    (b"15249\n", 6, "15249"),
    (b"15249;white-lion\n", 17, "15249"),
    (b"Submitted batch job 15249\n", 26, "15249"),
    (b"15249", 5, None),
    (b"15249\n", 65, None),
    (b"body 15249\n", 11, None),
])
def test_job_id_requires_a_complete_stdout_line(payload, written, expected):
    assert parse_job_id(payload, written) == expected


def test_e1_exec_roundtrips_and_legacy_fields_stay_unchanged():
    _, original = _sources()
    observed = original[1]
    legacy = encode_trusted_successful_exec_record(observed)
    extended = replace(observed, schema_version=TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1,
                       argv=b"sbatch\0", argv_bytes_total=7, argv_status="complete",
                       uid=40, gid=41, session_id=42, session_pid_namespace_inode=43,
                       realtime_min_ns=100, realtime_max_ns=120)
    assert decode_trusted_successful_exec_record(encode_trusted_successful_exec_record(extended)) == extended
    assert encode_trusted_successful_exec_record(decode_trusted_successful_exec_record(legacy)) == legacy
    with pytest.raises(ValueError):
        replace(observed, uid=40)
    with pytest.raises(ValueError):
        replace(extended, realtime_max_ns=99)


def test_native_job_id_resolves_contention_and_cross_checks_do_not_pick_a_candidate():
    _, (context, original, terminal) = _sources()
    schema = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1
    ctx = replace(context, schema_version=schema)
    argv = b"/usr/bin/sbatch\0--parsable\0--job-name=trial\0--chdir=/work\0/work/job.sh\0"
    first = replace(original, schema_version=schema, filename=b"/usr/bin/sbatch", filename_truncated=False,
                    argv=argv, argv_bytes_total=len(argv), argv_status="complete", uid=40, gid=41,
                    session_id=42, session_pid_namespace_inode=43, realtime_min_ns=100, realtime_max_ns=120)
    second = replace(first, sequence=2, tgid=first.tgid + 1, exec_pid=first.exec_pid + 1,
                     boot_ns=first.boot_ns + 1)
    writes = tuple(TrustedSbatchStdout(ctx.producer_instance_id, event.tgid, event.boot_ns, event.boot_ns + 2,
                                     2, job + b"\n") for event, job in ((first, b"1"), (second, b"2")))
    end = replace(terminal, schema_version=schema, kernel_events_observed=2, ring_events_submitted=2,
                  userspace_events_received=2, observations_written=2, stdout_captured=2)
    scheduler = dict(host=ctx.source_host, alloc_sid=42, uid=40, name="trial", workdir="/work",
                     command="/work/job.sh", dependency=None, submit_ns=0)
    stream = encode_trusted_successful_exec_stream((ctx, first, second, *writes, end))
    a, b = bindings((stream,), [dict(scheduler, job="1"), dict(scheduler, job="2", uid=41)])
    assert (a["verdict"], a["native_exec_sequence"]) == ("unique", 1)
    assert (b["verdict"], b["native_exec_sequence"], b["disagreements"]) == ("disagreement", 2, ["uid"])

    duplicate = encode_trusted_successful_exec_stream((
        replace(ctx, source_host="other-host"), first, second, writes[0], replace(writes[1], prefix=b"1\n"), end,
    ))
    ambiguous, = bindings((stream, duplicate), [dict(scheduler, job="1")])
    assert ambiguous["verdict"] == "ambiguous"
    assert len(ambiguous["candidates"]) == 3


def test_cleared_dependency_uses_native_arguments_and_submitted_script():
    from src.ambit.isc_e1_native import binding_for

    _, (context, original, _) = _sources()
    schema = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1
    ctx = replace(context, schema_version=schema)
    argv = b"/usr/bin/sbatch\0--parsable\0--job-name=trial\0--chdir=/work\0--dependency=afterok:9\0/work/job.sh\0"
    event = replace(original, schema_version=schema, filename=b"/usr/bin/sbatch", filename_truncated=False,
                    argv=argv, argv_bytes_total=len(argv), argv_status="complete", uid=40, gid=41,
                    session_id=42, session_pid_namespace_inode=43, realtime_min_ns=100, realtime_max_ns=120)
    output = TrustedSbatchStdout(ctx.producer_instance_id, event.tgid, event.boot_ns, event.boot_ns + 2, 2, b"1\n")
    scheduler = dict(job="1", host=ctx.source_host, alloc_sid=42, uid=40, name="trial", workdir="/work",
                     command="/work/job.sh", dependency=None, submit_ns=0)
    proof = dict(parent="9", parent_completed=True, submitted_script_sha256="a" * 64, expected_script_sha256="a" * 64)
    def bind(live=scheduler, evidence=proof):
        return binding_for(live, [(ctx, event, output)], dependency_evidence=evidence)

    good = bind()
    assert good["verdict"] == "unique"
    assert good["dependency_status"] == "cleared by scheduler; matched submission evidence"
    assert bind(dict(scheduler, dependency="afterok:8"))["disagreements"] == ["dependency"]
    assert bind(dict(scheduler, uid=43))["disagreements"] == ["uid"]
    assert bind(evidence=dict(proof, parent="8"))["disagreements"] == ["dependency"]
    assert bind(evidence=dict(proof, submitted_script_sha256="b" * 64))["disagreements"] == ["script digest"]
    assert bind(evidence=dict(proof, parent_completed=False))["verdict"] == "unresolved"
