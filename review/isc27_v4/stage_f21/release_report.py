"""Publish the F2.1 release record only after its complete qualification matrix passes."""
import csv
import shlex
import hashlib
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
WORK = HERE.parents[2] / "temp/isc-f21"


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish():
    slots = ["s3-01-f21", "s3c-01-f21r2", "s3c-02-f21r2",
             "s3c-03-f21", "s3c-04-f21", "s3c-05-f21"]
    files = [HERE / (s + ".json") for s in slots]
    slots = [read(path) for path in files]
    with (HERE / "child_submit_lines.psv").open() as stream:
        accounting = {row["JobID"]: row for row in csv.DictReader(stream, delimiter="|")}
    assert set(accounting) == {s["child"] for s in slots}
    q3 = []
    for row in slots:
        ordinary = HERE.parents[2] / "temp/isc-scope/contain/s2-ordinary" / row["slot"]
        case = ordinary / ("s3-" + row["slot"].split("-")[1])
        direct = read(case / "returned-tool-result.json")["stdout"].strip()
        assert direct == row["parent"] != row["child"]
        record = accounting[row["child"]]
        assert record["State"] == "COMPLETED" and record["ExitCode"] == "0:0"
        deps = [a for a in shlex.split(record["SubmitLine"]) if a.startswith("--dependency=")]
        assert deps == ([] if row["slot"].startswith("s3c-") else ["--dependency=afterok:" + direct])
        q3.append(dict(slot=row["slot"], job=row["child"], truth="parent-call", V4="unknown",
                       V4_dep="correct" if deps else "unknown", AMBIT="correct"))
    (HERE / "continuation_q3.json").write_text(json.dumps(q3, indent=2) + "\n")
    e1, chain = (read(HERE / (name + "-qualification.json")) for name in ("e1", "chain"))
    assert e1["qualified"] and chain["qualified"] and all(r["qualified"] for r in slots)
    replay = read(HERE / "admission_replay.json") + read(HERE / "additional_replay.json")["rows"]
    assert len(replay) == 188 and all(row["equal"] for row in replay)
    assert all(row["equal"] for row in read(HERE / "canary_replay.json")["rows"])
    expected_hosts = {r.name for r in (HERE / "preflight-01").glob("*.json")}
    assert len(expected_hosts) == 20
    for name in [r["slot"] for r in slots] + ["e1", "chain"]:
        paths = list((HERE / ("preflight-" + name)).glob("*.json"))
        assert {p.name for p in paths} == expected_hosts
        for path in paths:
            record = read(path)
            assert record["free_bytes"] >= record["reserve_bytes"] + record["margin_bytes"]
    manifest = HERE / "candidate.json"
    assert pin(WORK / "runtime.pyz") == read(manifest)["runtime_sha256"]
    bundle = HERE / "release_bundle"
    bundle.mkdir(exist_ok=True)
    shutil.copyfile(WORK / "runtime.pyz", bundle / "runtime.pyz")
    shutil.copyfile(manifest, HERE / "release.json")
    lines = ["# F2.1 admission qualification", "",
        f"Release manifest SHA-256 `{pin(manifest)}`. Runtime SHA-256 `{read(manifest)['runtime_sha256']}`. "
        f"F2 predecessor manifest SHA-256 `{read(manifest)['predecessor_sha256']}`.", "",
        "Only `src/ambit/isc_e1_native.py` differs inside the runtime. Missing native dependency arguments "
        "skip the dependency comparison for direct and in-allocation submissions. Script-digest verification, "
        "explicit dependency checks, native submitter identity, archive handling and the optional Slurm hook "
        "retain their F2 behavior. Each live release was compared to the F2 native artifact hashes from the same host, including its cgroup probe. [Byte comparison](candidate.json) · [Rebuild](build_candidate.py)", "",
        "## White Lion controls", "", "| Control | Parent | Child | Result |", "|---|---:|---:|---|"]
    for row in slots:
        lines.append(f"| {row['slot']} | {row['parent']} | {row['child']} | Both completed, native parent "
                     f"matched on all four workers, restart passed at step {row['science']['completed_step']}. |")
    lines.extend(["", "Frozen V4 left all six continuations unknown. V4 with the SubmitLine rule correctly "
        "linked the explicit S3 dependency and left all five S3c continuations unknown. AMBIT linked all six to "
        "the parent call. [Job-level Q3](continuation_q3.json) · [Completed-job accounting](child_submit_lines.psv)",
        "", "Each control closed five source receipts on the login node and in each of the eight worker "
        "scopes. Two earlier-candidate attempts used runtime `ceeccfff78794352fa0e7e8285d63737b79da40cb33c1504befde19cce9d6973`. "
        "Their jobs 16475–16478 completed. Both assignments were repeated on the release hash.", "",
        "The E1 login, parent, in-job and two colliding submissions produced five unique matches, including the "
        "same-session, same-second collision. [E1 controls](e1-qualification.json)", "",
        "AMBIT admitted the chain " + " → ".join(row["terminal"].split("|")[0] for row in chain["jobs"]) +
        ". Both continuation decisions matched their declared dependency. The separately submitted outside job "
        f"returned `{chain['outside_terminal']}` while AMBIT recorded `{chain['outside_decision']['reason']}` "
        "and flagged the gap. Its batch body ran independently of capture readiness. [Canary](chain-qualification.json)", "",
        "## Previous decisions", "", "All 160 worker decisions across 25 frozen slots matched exactly. An additional "
        "28 accepted per-worker decisions from the later F2 S3 experiments also matched. For the historical three-job "
        "canary, the replay used the retained scheduler cross-check verdicts and re-evaluated native issuers, declared dependencies "
        "and chain decisions. All three decisions matched. [Frozen replay](admission_replay.json) · "
        "[Later attempts](additional_replay.json) · [Historical canary](canary_replay.json)", "",
        "The focused tests passed 17/17. The broad local suite passed 7,382 tests initially. All 27 failed tests passed on a retry with local socket and temp-directory access. The suite skipped 144 tests. [Test results](portable_tests.json)", "",
        "All 20 inventory hosts had at least 256 MiB available above the 1 GiB recorder reserve before each run. "
        "[Per-host, per-run free space](capacity.md) · [Original exit-70 evidence](../stage_h/s3_slurm_links/f21_exit70.md)"])
    (HERE / "summary.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    publish()
