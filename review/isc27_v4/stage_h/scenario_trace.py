"""Extract already-executed ordered login command witnesses from the accepted scenarios."""
import base64
from collections import Counter
import hashlib
import json
from pathlib import Path
import tarfile
import sys

SELECTION = {
    "s1-01": "s1-s1-01",
    "s2-01": "s2-s2-01-r2",
    "s3-01": "s2-s3-01-f2",
    "s4-01": "s1-s4-01-f1",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decode(value):
    if value["encoding"] != "base64":
        raise ValueError("unexpected native byte encoding")
    return base64.b64decode(value["data"],validate=True)


def category(filename, ordinal):
    if ordinal==1:
        return "controller_bootstrap"
    if filename=="/usr/bin/sbatch":
        return "submission"
    if filename in ("/usr/bin/sacct","/usr/bin/squeue","/usr/bin/scontrol"):
        return "scheduler_query"
    return "fork_exec"


def extract(ledger, workspace):
    source = json.loads(ledger.read_bytes())["rows"]
    join_source = ledger.with_name("submission_joins.json")
    result = []
    for case, slug in SELECTION.items():
        name = f"{slug}-replay-white-lion-login.tar.gz"
        archive = workspace/name
        matches = [row for row in source if row["slot"]==case and
                   row["cohort_status"] in ("accepted","replay-equivalent") and
                   any(Path(path).name==name for path in row["archives_sha256"])]
        accepted, = matches
        pin, = [value for path,value in accepted["archives_sha256"].items() if Path(path).name==name]
        if sha(archive.read_bytes())!=pin:
            raise ValueError(f"{case}: archive digest differs")
        with tarfile.open(archive, "r:gz") as opened:
            member, = [m for m in opened.getmembers() if m.isfile() and m.name.endswith("/success/events.jsonl")]
            manifest = opened.extractfile(member.name.removesuffix("success/events.jsonl")+"SHA256SUMS").read()
            raw = opened.extractfile(member).read()
            match = f"{sha(raw)}  success/events.jsonl".encode()
            if match not in manifest.splitlines():
                raise ValueError(f"{case}: successful exec member differs from archive manifest")
        rows = [json.loads(line) for line in raw.splitlines()]
        context, = [x["payload"] for x in rows if x["record_kind"]=="context"]
        observations = [x["payload"] for x in rows if x["record_kind"]=="observation"]
        printed = {(x["payload"]["tgid"],x["payload"]["exec_boot_ns"]):decode(x["payload"]["prefix"]).decode().strip()
                   for x in rows if x["record_kind"]=="sbatch_stdout"}
        commands = []
        for ordinal, payload in enumerate(observations,1):
            if payload["argv_status"]!="complete" or payload["filename_truncated"]:
                raise ValueError(f"{case}: selected sequence has incomplete argv")
            args = decode(payload["argv"]).removesuffix(b"\0").split(b"\0")
            executable = decode(payload["filename"]).decode()
            row = dict(ordinal=ordinal, exec_boot_ns=payload["boot_ns"], executable=executable,
                       argv=[item.decode() for item in args], pid=payload["tgid"],
                       category=category(executable,ordinal))
            if row["category"]=="submission":
                row["original_job_id"] = printed[(payload["tgid"],payload["boot_ns"])]
            commands.append(row)
        if not any(row["category"]=="submission" for row in commands):
            raise ValueError(f"{case}: no bound login submission")
        elapsed = (commands[-1]["exec_boot_ns"]-commands[0]["exec_boot_ns"])/1e9
        result.append(dict(case=case, archive_sha256=pin,archive_file=name,stream_member=member.name,
                           stream_sha256=sha(raw),controller_host=context["source_host"],
                           boot_id=context["boot_id"],elapsed_boot_seconds=elapsed,commands=commands,
                           category_counts=dict(Counter(row["category"] for row in commands))))
    s3, = [row for row in json.loads(join_source.read_bytes())["rows"]
           if row["run_id"].endswith("-f2/s3-01")]
    parent, child = (s3["roles"][role] for role in ("parent","child"))
    if child["verdict"] != "unique" or child["native_host"]=="white-lion-login":
        raise ValueError("the S3 continuation is not bound to a worker")
    return dict(status="retained_source_observations_only", ordered_sessions=result,
                successful_controller_execs=sum(len(row["commands"]) for row in result),
                observed_login_submissions=sum(row["category_counts"]["submission"] for row in result),
                s3_worker_submission=dict(parent_job=parent["job"], child_job=child["job"],
                    native_host=child["native_host"], native_exec_sequence=child["native_exec_sequence"],
                    ledger_sha256=sha(join_source.read_bytes())),
                note="Raw native execs are evidence, not an executable plan or a claim that every exec was a tool call.")


if __name__=="__main__":
    ledger, workspace, output = map(Path,sys.argv[1:])
    output.write_text(json.dumps(extract(ledger,workspace),indent=2,sort_keys=True)+"\n")
