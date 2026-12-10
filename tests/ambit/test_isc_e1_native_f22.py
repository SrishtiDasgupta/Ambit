from dataclasses import replace

import pytest

from src.ambit.isc_e1_native import binding_for, submission_argument_checks
from src.ambit.schemas.trusted_successful_exec import TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1, TrustedSbatchStdout
from tests.ambit.test_trusted_successful_exec import _sources


@pytest.mark.parametrize(("args", "checks"), [
    (("--exclusive", "-N", "2", "-n8", "-vH", "-Jtrial", "--chdir", "/work", "/work/job.sh"),
     {"name": "trial", "workdir": "/work", "command": "/work/job.sh"}),
    (("--job-name=trial", "--future-opt", "maybe", "--chdir=/other", "/work/job.sh"), {"name": "trial"}),
    (("--future=maybe", "--job-name=trial", "/work/job.sh", "--chdir=/script-operand"),
     {"name": "trial", "command": "/work/job.sh"}),
    (("--job-name=first", "-Jother", "--", "/work/job.sh"), {"command": "/work/job.sh"}),
    (("--wrap", "/bin/true"), {}),
    (("--wrap=/bin/true", "--job-name=trial"), {"name": "trial"}),
    (("--chdir", "relative", "job.sh"), {}),
])
def test_extracts_only_confident_argv_checks(args, checks):
    assert submission_argument_checks(("/usr/bin/sbatch", *args)) == checks


def test_printed_id_binds_with_unavailable_argv_and_crosschecks_can_only_reject():
    _, (context, original, _) = _sources()
    schema = TRUSTED_SUCCESSFUL_EXEC_SCHEMA_E1
    ctx = replace(context, schema_version=schema)
    event = replace(original, schema_version=schema, filename=b"/usr/bin/sbatch", filename_truncated=False,
                    argv=b"", argv_bytes_total=0, argv_status="unavailable", uid=40, gid=41,
                    session_id=42, session_pid_namespace_inode=43, realtime_min_ns=100, realtime_max_ns=120)
    output = TrustedSbatchStdout(ctx.producer_instance_id, event.tgid, event.boot_ns, event.boot_ns + 2, 2, b"1\n")
    scheduler = dict(job="1", host=ctx.source_host, alloc_sid=42, uid=40, name="trial", workdir="/work",
                     command="/work/job.sh", dependency=None, submit_ns=0)
    assert binding_for(scheduler, [(ctx, event, output)])["verdict"] == "unique"
    assert binding_for(dict(scheduler, uid=99), [(ctx, event, output)])["disagreements"] == ["uid"]
    assert binding_for(dict(scheduler, job="2"), [(ctx, event, output)])["verdict"] == "unresolved"

    raw = b"/usr/bin/sbatch\0--job-name=wrong\0--future=unknown\0--hold\0/work/job.sh\0"
    event = replace(event, argv=raw, argv_bytes_total=len(raw), argv_status="complete")
    assert binding_for(scheduler, [(ctx, event, output)])["disagreements"] == ["name"]
