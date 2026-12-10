"""Replay F2.1's argument parser and binding on offline sbatch fixtures."""
from dataclasses import replace
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import tarfile
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "release_bundle/runtime.pyz"
MANIFEST_SHA = "6f8fb7877e5701b45abee0c5c9d4343280476463dfb25f1397a7b9aa944c0599"
E4 = ROOT / "e4_darshan"
EXECUTABLE = "/usr/bin/sbatch"
NAME = "--job-name=trial"
CHDIR = "--chdir=/work"
SCRIPT = "/work/job.sh"
DEFAULT_FIELDS = (NAME, CHDIR)
FLAVOR = "retained E4 witnesses; varied argv and scheduler fields are synthetic"


def pin(data: bytes) -> str:
    return sha256(data).hexdigest()


def source(root: Path, label: str, job: str):
    from src.ambit.isc_e1_native import submission_witnesses
    from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

    directory = root / label
    with tarfile.open(directory / "white-lion-login.tar.gz", "r:gz") as archive:
        raw = archive.extractfile("replay/success/events.jsonl").read()
    (witness,) = [row for observed, row in submission_witnesses(decode_successful_exec_with_stdout(raw))
                  if observed == job]
    return witness, raw


def argv_bytes(args, event):
    raw = b"".join(arg.encode() + b"\0" for arg in (EXECUTABLE, *args))
    return replace(event, argv=raw, argv_status="complete", argv_bytes_total=len(raw))


def cases():
    standard = (*DEFAULT_FIELDS, SCRIPT)
    return [
        ("canonical --opt=value", standard, "bound", {}),
        ("--parsable", ("--parsable", *standard), "bound", {}),
        ("no explicit options", (SCRIPT,), "unknown", {}),
        ("--exclusive bare", ("--exclusive", *standard), "unknown", {}),
        ("--requeue bare", ("--requeue", *standard), "unknown", {}),
        ("--hold bare (PENDING)", ("--hold", *standard), "unknown", {"state": "PENDING"}),
        ("-N 2", ("-N", "2", *standard), "unknown", {}),
        ("-n8", ("-n8", *standard), "unknown", {}),
        ("combined short flags -vH", ("-vH", *standard), "unknown", {"state": "PENDING"}),
        ("--nodes=2 and --ntasks=8", ("--nodes=2", "--ntasks=8", *standard), "bound", {}),
        ("--export=ALL,FOO=blue", ("--export=ALL,FOO=blue", *standard), "bound", {}),
        ("--nodes 2", ("--nodes", "2", *standard), "unknown", {}),
        ("--job-name trial", ("--job-name", "trial", CHDIR, SCRIPT), "unknown", {}),
        ("--chdir /work", (NAME, "--chdir", "/work", SCRIPT), "unknown", {}),
        ("#SBATCH resource directive only", standard, "bound",
         {"script_directives": ["#SBATCH --exclusive", "#SBATCH --nodes=2"]}),
        ("#SBATCH supplies name and workdir", (SCRIPT,), "unknown",
         {"script_directives": ["#SBATCH --job-name=trial", "#SBATCH --chdir=/work"]}),
        ("--wrap= with no script", (*DEFAULT_FIELDS, "--wrap=/bin/true"), "unknown", {"command": "(wrapped)"}),
        ("--wrap with separate value and no script", (*DEFAULT_FIELDS, "--wrap", "/bin/true"), "unknown",
         {"command": "(wrapped)"}),
        ("environment variable supplies job name", (CHDIR, SCRIPT), "unknown",
         {"submit_environment": {"SBATCH_JOB_NAME": "trial"}}),
        ("environment resource setting with explicit argv identity", standard, "bound",
         {"submit_environment": {"SBATCH_NODES": "2"}}),
        ("unknown future --option=value", ("--fictional-future-option=blue", *standard), "bound", {}),
        ("unknown future --option value", ("--fictional-future-option", "blue", *standard), "unknown", {}),
        ("unknown future bare flag", ("--fictional-future-option", *standard), "unknown", {}),
        ("repeat --job-name", (*DEFAULT_FIELDS, NAME, SCRIPT), "unknown", {}),
        ("ordinary relative script", (*DEFAULT_FIELDS, "job.sh"), "unknown", {}),
        ("script operand after -- delimiter", (*DEFAULT_FIELDS, "--", SCRIPT), "unknown", {}),
        ("batch script takes an argument", (*standard, "payload"), "unknown", {}),
        ("--wait", ("--wait", *standard), "bound", {}),
    ]


def inspect(scheduler, records):
    from src.ambit.isc_e1_native import binding_for, submission_witnesses
    from src.ambit.isc_transitive_scope import decide

    witnesses = [proof for job, proof in submission_witnesses(records) if job == scheduler["job"]]
    live = binding_for(scheduler, witnesses, allow_wait=True)
    strict = binding_for(scheduler, witnesses)
    decision = decide(scheduler["job"], [({"kind": "controller", "host": scheduler["host"]}, live)], {})
    outcome = "bound" if decision["admitted"] else "unknown" if live["disagreements"] == [
        "exec arguments unavailable"] or not witnesses else "other"
    return dict(outcome=outcome, binding=live, binding_without_wait_special_case=strict["verdict"],
                admitted=decision["admitted"], flagged=decision["flagged"], admission_reason=decision["reason"])


def run() -> dict:
    manifest = (ROOT / "release.json").read_bytes()
    assert pin(manifest) == MANIFEST_SHA
    assert pin(FROZEN.read_bytes()) == json.loads(manifest)["runtime_sha256"]
    sys.path.insert(0, str(FROZEN))
    from src.ambit import isc_e1_native, isc_e1a_binding, isc_transitive_scope

    modules = (isc_e1_native, isc_e1a_binding, isc_transitive_scope)
    assert all(module.__file__.startswith(str(FROZEN) + "/") for module in modules)
    with ZipFile(FROZEN) as bundle:
        pins = {module.__name__: pin(bundle.read(module.__name__.replace(".", "/") + ".py")) for module in modules}
    (ctx, event, receipt), native = source(E4, "noaa-s1-1-r4", "16523")
    scheduler_source = E4 / "noaa-s1-1-r4/white-lion-node6.json.gz"
    scheduler_bytes = scheduler_source.read_bytes()
    actual = json.loads(json.loads(gzip.decompress(scheduler_bytes))["stdout"])["live_scheduler"]
    actual_result = inspect(actual, (ctx, event, receipt))
    assert actual_result["outcome"] == "bound"
    scheduler = dict(actual, name="trial", workdir="/work", command=SCRIPT, dependency=None)
    rows = []
    for label, args, expected, effects in cases():
        changed = argv_bytes(args, event)
        local = {**scheduler, **{key: effects[key] for key in ("state", "command") if key in effects}}
        parsed = isc_e1a_binding.argv_fields(tuple(item.decode() for item in changed.observed_argv))
        result = inspect(local, (ctx, changed, receipt))
        assert result["outcome"] == expected, label
        if not result["admitted"]:
            assert result["flagged"] and result["binding"]["verdict"] != "unique", label
        normalized = args if "--wait" not in args else tuple(argument for argument in args if argument != "--wait")
        live_fields = isc_e1a_binding.argv_fields((EXECUTABLE, *normalized))
        assert live_fields is not None or not result["admitted"], label
        rows.append(dict(case=label, argv=[EXECUTABLE, *args],
                         parser="parsed" if live_fields is not None else "rejected",
                         raw_parser="parsed" if parsed is not None else "rejected",
                         parsed_fields=live_fields, raw_parsed_fields=parsed,
                         off_argv_or_scheduler_context=effects, **result))

    canonical = argv_bytes((*DEFAULT_FIELDS, SCRIPT), event)
    cases_negative = []
    for key, wrong in dict(uid=event.uid + 1, alloc_sid=event.session_id + 1,
                           host="other-host", name="other", workdir="/other", command="/other/job.sh",
                           submit_ns=actual["submit_ns"] + 3600 * 10**9).items():
        result = inspect(dict(scheduler, **{key: wrong}), (ctx, canonical, receipt))
        assert result["outcome"] == "other" and not result["admitted"] and key in result["binding"]["disagreements"]
        cases_negative.append(dict(case=f"contradict scheduler {key}", **result))
    result = inspect(dict(scheduler, dependency="afterok:999"),
                     (ctx, argv_bytes((*DEFAULT_FIELDS, "--dependency=afterok:123", SCRIPT), event), receipt))
    assert result["outcome"] == "other" and "dependency" in result["binding"]["disagreements"]
    cases_negative.append(dict(case="contradict scheduler dependency", **result))
    result = inspect(dict(scheduler, job="777"), (ctx, canonical, receipt))
    assert result["outcome"] == "unknown" and not result["binding"]["candidates"]
    cases_negative.append(dict(case="different printed job ID", **result))
    for label, no_print in (("missing print", (ctx, canonical,)),
                            ("print from wrong execution lifetime", (ctx, canonical, replace(receipt, exec_boot_ns=receipt.exec_boot_ns-1)))):
        result = inspect(scheduler, no_print)
        assert result["outcome"] == "unknown" and not result["binding"]["candidates"]
        cases_negative.append(dict(case=label, **result))
    competing = replace(canonical, tgid=canonical.tgid + 1, exec_pid=canonical.exec_pid + 1,
                        boot_ns=canonical.boot_ns + 1, sequence=canonical.sequence + 1)
    result = inspect(scheduler, (ctx, canonical, competing, receipt,
                                 replace(receipt, tgid=competing.tgid, exec_boot_ns=competing.boot_ns)))
    assert not result["admitted"] and result["binding"]["verdict"] == "ambiguous"
    cases_negative.append(dict(case="same printed ID from two matching sbatch executions", **result))
    unavailable = replace(canonical, argv=b"", argv_bytes_total=0, argv_status="unavailable")
    result = inspect(scheduler, (ctx, unavailable, receipt))
    assert result["outcome"] == "unknown" and not result["admitted"]
    cases_negative.append(dict(case="argv capture unavailable", **result))

    (failed_ctx, failed_event, failed_print), failed_native = source(E4, "noaa-s1-1", "16520")
    failed_path = E4 / "noaa-s1-1/white-lion-node6.json.gz"
    failed_row = json.loads(json.loads(gzip.decompress(failed_path.read_bytes()))["stdout"])
    flag = failed_row["flagged_submissions"]["16520"]
    assert failed_event.argv_status == "complete" and b"--exclusive" in failed_event.observed_argv
    assert isc_e1a_binding.argv_fields(tuple(arg.decode() for arg in failed_event.observed_argv
                                            if arg != b"--wait")) is None
    assert flag["binding"]["disagreements"] == ["exec arguments unavailable"]
    assert not flag["admitted"] and flag["flagged"]
    return dict(method=FLAVOR, release_manifest_sha256=MANIFEST_SHA, runtime_sha256=pin(FROZEN.read_bytes()),
                runtime_members_sha256=pins, positive_control=dict(**actual_result, native_sha256=pin(native),
                scheduler_receipt_sha256=pin(scheduler_bytes)),
                rejected_field_control=dict(job="16520", host=failed_ctx.source_host,
                printed_job=failed_print.prefix.decode().strip(), argv_status=failed_event.argv_status,
                argv_bytes=failed_event.argv_bytes_total, native_sha256=pin(failed_native),
                worker_receipt_sha256=pin(failed_path.read_bytes()), worker_flag=flag),
                option_cases=rows, rejection_controls=cases_negative)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
