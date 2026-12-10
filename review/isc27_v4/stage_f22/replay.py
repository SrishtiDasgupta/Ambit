"""Audit preserved admissions using the two pinned runtimes and retained witnesses."""
from collections import Counter
import base64
import gzip
import json
from pathlib import Path
import sys
import tarfile
import types
from zipfile import ZipFile

from build_candidate import OUT, REPO, PREDECESSOR, MEMBER, pin

sys.path.insert(0, str(OUT / "release_bundle/runtime.pyz"))
from src.ambit.isc_e1_native import binding_for, bindings, submission_argument_checks, submission_witnesses
from src.ambit.isc_e1a_binding import argv_fields, parse_snapshot
from src.ambit.isc_transitive_scope import decide
from src.ambit.storage.json_trusted_successful_exec import decode_successful_exec_with_stdout

REVIEW = OUT.parent
TEMP = REPO / "temp"
SCENARIOS = TEMP / "isc-scope/contain"


def load(path: Path):
    data = path.read_bytes()
    result = json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)
    if isinstance(result, dict) and isinstance(result.get("stdout"), str) and result["stdout"].startswith("{"):
        return json.loads(result["stdout"])
    return result


def frozen_reference():
    runtime = PREDECESSOR / "release_bundle/runtime.pyz"
    assert pin(runtime.read_bytes()) == load(PREDECESSOR / "release.json")["runtime_sha256"]
    module = types.ModuleType("src.ambit._f21_reference")
    module.__package__ = "src.ambit"
    with ZipFile(runtime) as archive:
        exec(compile(archive.read(MEMBER), MEMBER, "exec"), module.__dict__)
    return module


def load_stream(data: bytes, scope: dict):
    return scope, list(submission_witnesses(decode_successful_exec_with_stdout(data)))


def archives(path: Path):
    with tarfile.open(path) as archive:
        members = set(archive.getnames())
        for member in sorted(members):
            if member.endswith("replay/success/events.jsonl"):
                prefix = member.removesuffix("success/events.jsonl")
                scope_path = prefix + "capture-profile.json"
                if scope_path in members:
                    source = load_stream(archive.extractfile(member).read(),
                                         json.load(archive.extractfile(scope_path))["observed_cgroup"])
                    yield source


def compare(reference, scheduler, sources, existing, recorded=None):
    results = []
    for evaluate in (reference.binding_for, binding_for):
        observations = []
        for scope, rows in sources:
            candidates = [witness for job, witness in rows if job == scheduler["job"]]
            proof = (recorded or {}).get("binding", {}).get("submission_evidence") if candidates else None
            observations.append((scope, evaluate(scheduler, candidates, allow_wait=True, dependency_evidence=proof)))
        results.append(decide(scheduler["job"], observations, existing))
    old, new = results
    result = dict(job=scheduler["job"], equal=old == new, formerly_admitted=old["admitted"],
                  currently_admitted=new["admitted"], matches_recorded=None if recorded is None else old == recorded)
    if old != new or result["matches_recorded"] is False:
        result.update(reference=old, candidate=new, recorded=recorded)
    return result


def scenarios(reference):
    final_ledger = load(REVIEW / "stage_f2/attempts.json")["rows"]
    historical = {row["slot"]: row["decisions"] for row in load(REVIEW / "stage_f2/admission_replay.json")["rows"]}
    canonical = {}
    for entry in final_ledger:
        if entry["cohort_status"] in {"accepted", "replay-equivalent"}:
            login, = [name for name in entry["archives_sha256"] if name.endswith("-white-lion-login.tar.gz")]
            path = REPO / login
            assert pin(path.read_bytes()) == entry["archives_sha256"][login]
            canonical[path.name.removesuffix("-replay-white-lion-login.tar.gz")] = entry["slot"]
    labels = sorted({path.name.split("-result-")[0] for path in SCENARIOS.glob("*-result-white-lion-node*.json")
                     if path.name.startswith(("s1-s1-", "s2-s2-", "s2-s2b-", "s2-s3-", "s2-s3b-",
                                              "s2-s3c-", "s1-s4-"))})
    for label in labels:
        slot = canonical.get(label)
        source_paths = sorted(SCENARIOS.glob(f"{label}-replay-*.tar.gz"))
        sources = [entry for path in source_paths for entry in archives(path)]
        # A given admitted worker can be the submitter. Keep all preserved host streams.
        unique_sources = {}
        for scope, witnesses in sources:
            key = (scope["host"], scope["boot_id"], scope["cgroup_id"])
            unique_sources.setdefault(key, (scope, witnesses))
        candidate_sources = list(unique_sources.values())
        for path in sorted(SCENARIOS.glob(f"{label}-result-white-lion-node*.json")):
            report = load(path)
            host = path.stem.split("-result-")[1]
            candidates = report.get("scopes", {"profile": report})
            decisions = {}
            for role, record in sorted(candidates.items(), key=lambda item: item[0] == "child"):
                scheduler = record.get("live_scheduler")
                if not scheduler:
                    continue
                job = str(scheduler["job"])
                recorded = record.get("submission_admission") or historical.get(slot, {}).get(job)
                context = dict(family="scenario", slot=slot, run=label, host=host, role=role, job=job)
                if not any(j == job for _, rows in candidate_sources for j, _ in rows):
                    yield dict(context, status="native printed witness unavailable")
                    continue
                yield dict(context, status="compared",
                           **{key: value for key, value in compare(reference, scheduler, candidate_sources,
                                  decisions, recorded).items() if key != "job"})
                if recorded and recorded.get("admitted"):
                    decisions[job] = recorded
            flags = report.get("flagged_submissions", {})
            for job, row in flags.items():
                if row.get("flagged") and job not in decisions:
                    yield dict(family="scenario", slot=slot, run=label, host=host, job=job,
                               status="flag retained without independent live scheduler row", reason=row["reason"])


def storms(reference):
    root = REVIEW / "stage_h/e3/e3c_submission_storm"
    for path in sorted(root.glob("isc-e3c-*-white-lion-login.json.gz")):
        label = path.name.removesuffix("-white-lion-login.json.gz")
        login = load(path)
        adjudication = login.get("adjudication", {})
        if not adjudication.get("decisions"):
            yield dict(family="storm", run=label, status="no recorded admission decisions")
            continue
        node = load(root / f"{label}-white-lion-node6.json.gz")
        sources = []
        for host, row in (("white-lion-login", login), ("white-lion-node6", node)):
            path = root / f"{label}-{host}-success.jsonl.gz"
            if path.exists():
                sources.append(load_stream(gzip.decompress(path.read_bytes()),
                               row["release"]["capture_profile"]["observed_cgroup"]))
        parent = node.get("admission_parent")
        prior = {parent["job"]: parent} if parent else {}
        if parent and node.get("scheduler_parent"):
            yield dict(family="storm", run=label, role="worker-parent", status="compared",
                       **compare(reference, node["scheduler_parent"], sources, {}, parent))
        for job, decision in adjudication["decisions"].items():
            fields = adjudication["scheduler"].get(job, {}).get("fields")
            if fields and sources:
                yield dict(family="storm", run=label, status="compared",
                           **compare(reference, fields, sources, prior, decision))
            else:
                yield dict(family="storm", run=label, job=job, status="scheduler snapshot or raw stream unavailable")


def e1(reference):
    root = TEMP / "isc-f21/e1"
    native = [p.read_bytes() for p in sorted(root.glob("*-success.jsonl"))]
    scheduler = [parse_snapshot(load(p)["stdout"]) for p in sorted(root.glob("*-scheduler.json"))]
    for fields, old, new in zip(scheduler, reference.bindings(native, scheduler), bindings(native, scheduler), strict=True):
        yield dict(family="E1 control", job=fields["job"], status="compared", equal=old == new,
                   formerly_admitted=old["verdict"] == "unique", currently_admitted=new["verdict"] == "unique")


def e2b(reference):
    root = REVIEW / "stage_g/e2b/runs"
    local_export = TEMP / "isc-f22-e2b/native.json"
    retained = load(local_export) if local_export.is_file() else {}
    for path in sorted(root.glob("*.json.gz")):
        report = load(path)
        name = path.name.removesuffix(".json.gz")
        stream = retained.get(name)
        login = report["hosts"]["white-lion-login"]
        sources = []
        if stream and stream.get("base64"):
            raw = base64.b64decode(stream["base64"], validate=True)
            receipt = login["terminal"]["storage"]["archive_terminal_receipts"]["success"]
            assert pin(raw) == stream["sha256"] and stream["terminal_sha256"] == receipt["terminal_sha256"]
            sources = [load_stream(raw, login["release"]["capture_profile"]["observed_cgroup"])]
        for host, row in report["hosts"].items():
            decision = row.get("decision") or {}
            if decision.get("binding"):
                if sources and row.get("scheduler"):
                    yield dict(family="E2b", run=name, host=host, status="compared",
                               stream_sha256=stream["sha256"],
                               **compare(reference, row["scheduler"], sources, {}, decision))
                else:
                    yield dict(family="E2b", run=name, host=host, job=decision["job"],
                               status="recorded admission, raw argv stream unavailable")
            elif row.get("scheduler") and report["mode"] == "off":
                yield dict(family="E2b", run=name, host=host, job=row.get("job"),
                           status="OFF, no E1 observation expected")


def e4_counterexample(reference):
    root = PREDECESSOR / "e4_darshan"
    for label in ("noaa-s1-1", "noaa-s1-1-r2"):
        path = root / label
        sources = list(archives(path / "white-lion-login.tar.gz"))
        worker = load(path / "white-lion-node6.json.gz")
        for job, flag in worker["flagged_submissions"].items():
            # The live snapshot was not exported. Recover argv-derived name/path as explicit
            # inputs for this counterfactual, keeping the real native witness and old decision.
            (scope, (_, event, _)), = [(s, w) for s, rows in sources for j, w in rows if j == job]
            fields = dict(job=job, host=scope["host"], uid=event.uid, alloc_sid=event.session_id,
                          submit_ns=event.realtime_min_ns, dependency=None)
            argv = tuple(a.decode() for a in event.observed_argv if a not in {b"--wait", b"--exclusive"})
            from src.ambit.isc_e1a_binding import argv_fields
            fields.update(argv_fields(argv))
            yield dict(family="E4 counterfactual", run=label,
                       status="synthetic matching scheduler cross-checks; actual rejection retained",
                       **compare(reference, fields, sources, {}, flag))


def e3_canary(reference):
    root = REVIEW / "stage_h/e3/qualification/evidence"
    local_export = TEMP / "isc-f22-canary/native.json"
    retained = load(local_export) if local_export.is_file() else {}
    sources = []
    decisions = []
    for path in sorted(root.glob("white-lion*.json.gz")):
        host = path.name.removesuffix(".json.gz")
        report = load(path)
        for role, row in report.get("captures", {"login": report}).items():
            saved = retained.get(f"{host}-{role}", {})
            if saved.get("base64"):
                raw = base64.b64decode(saved["base64"], validate=True)
                receipt = row["terminal"]["storage"]["archive_terminal_receipts"]["success"]
                assert pin(raw) == saved["sha256"] and saved["terminal_sha256"] == receipt["terminal_sha256"]
                sources.append(load_stream(raw, row["release"]["capture_profile"]["observed_cgroup"]))
            if row.get("scheduler") and row.get("decision"):
                decisions.append((host, role, row["scheduler"], row["decision"]))
    prior = {row["job"]: row for _, _, _, row in decisions if row["admitted"]}
    for host, role, scheduler, recorded in decisions:
        job = recorded["job"]
        if not any(witness_job == job for _, witnesses in sources for witness_job, _ in witnesses):
            yield dict(family="E3 canary", host=host, role=role, job=job, status="raw printed witness unavailable")
        else:
            yield dict(family="E3 canary", host=host, role=role, status="compared",
                       **compare(reference, scheduler, sources, {j: row for j, row in prior.items() if j != job}, recorded))


def legacy_canaries():
    f2_sources = []
    preserved = TEMP / "isc-f21/f2-canary"
    for path in sorted(preserved.glob("*/success/events.jsonl")):
        f2_sources.append(load_stream(path.read_bytes(), load(path.parent.parent / "capture-profile.json")["observed_cgroup"]))
    f21_sources = []
    export = TEMP / "isc-f22-transitive/native.json"
    if export.is_file():
        for key, source in load(export).items():
            if not source.get("base64"):
                continue
            row = load(TEMP / "isc-f21/chain/qualification" / (key + ".json"))
            raw = base64.b64decode(source["base64"], validate=True)
            receipt = row["terminal"]["storage"]["archive_terminal_receipts"]["success"]
            assert pin(raw) == source["sha256"] and source["terminal_sha256"] == receipt["terminal_sha256"]
            f21_sources.append(load_stream(raw, row["release"]["capture_profile"]["observed_cgroup"]))
    for stage in ("stage_f2", "stage_f21"):
        if stage == "stage_f2":
            report = load(REVIEW / stage / "qualification.json")["captures"]
            decisions = [row["decision"] for row in report.values() if row.get("decision")]
            sources = f2_sources
        else:
            report = load(REVIEW / stage / "chain-qualification.json")
            decisions = [row["decision"] for row in report["jobs"]] + [report["outside_decision"]]
            sources = f21_sources
        for row in decisions:
            witnesses = [proof for scope, rows in sources for job, proof in rows if job == row["job"]]
            detail = {}
            if row["admitted"] and len(witnesses) == 1:
                context, event, output = witnesses[0]
                argv = tuple(a.decode("utf-8", "surrogateescape") for a in event.observed_argv)
                previous = argv_fields(tuple(arg for arg in argv if arg != "--wait"))
                relevant = {field: value for field, value in (previous or {}).items() if value is not None}
                detail = dict(native_identity_matches=(context.source_host, event.sequence, event.boot_ns, output.boot_ns) ==
                              (row["binding"]["native_host"], row["binding"]["native_exec_sequence"],
                               row["binding"]["exec_boot_ns"], row["binding"]["write_boot_ns"]),
                              argv_crosschecks_equivalent=bool(previous) and relevant == submission_argument_checks(argv))
            elif not row["admitted"] and sources:
                detail["printed_witness_count"] = len(witnesses)
            yield dict(family="transitive canary", run=stage, job=row["job"],
                       status="original observer decision retained; full independent scheduler snapshot unavailable",
                       recorded_admitted=row["admitted"], **detail)


def main():
    candidate = load(OUT / "candidate.json")
    assert pin((OUT / "release_bundle/runtime.pyz").read_bytes()) == candidate["runtime_sha256"]
    reference = frozen_reference()
    rows = [*scenarios(reference), *storms(reference), *e1(reference), *e2b(reference), *e3_canary(reference),
            *legacy_canaries(), *e4_counterexample(reference)]
    summary = Counter((row["family"], row["status"], row.get("equal")) for row in rows)
    print(json.dumps(dict(candidate_sha256=candidate["runtime_sha256"], totals=[
        dict(family=family, status=status, equal=equal, rows=count)
        for (family, status, equal), count in sorted(summary.items(), key=lambda item: str(item[0]))
    ], rows=rows), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
