"""Verify and publish the Stage F2 candidate, its evidence, and held designs."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tarfile

from .isc_perf_p3b import abba
from .isc_perf_p3b_report import micro_summary, read_block
from .isc_scope_acceptance import pin
from .isc_scope_p3b_review import V3, V3_SHA256
from .isc_scope_stage_f_freeze import read, write


def publish_p3b(work: Path, destination: Path, runtime_sha256: str) -> list[dict]:
    output = destination / "p3b"
    output.mkdir(exist_ok=True)
    raw_output = output / "raw"
    raw_output.mkdir(exist_ok=True)
    schedule = abba(include_outside=True)
    rows, inputs = [], {}
    for host in ("white-lion-node1", "white-lion-node2"):
        path = work / f"micro-shared-scope01/{host}.tar.gz"
        staged = work / f"p3b-stage-{host}.json"
        stage = read(staged)
        with tarfile.open(path, "r:gz") as archive:
            traces = [json.load(archive.extractfile(item)) for item in archive.getmembers()
                      if item.isfile() and item.name.endswith("/arm.json")]
        if stage["scoped_runtime_sha256"] != runtime_sha256 or any(
                trace.get("scoped_runtime_sha256") != runtime_sha256 for trace in traces):
            raise ValueError(f"{host}: the P3b candidate runtime differs")
        measured = sorted(read_block(path, stage, include_outside=True), key=lambda row: row["index"])
        if [row["mode"] for row in measured] != schedule:
            raise ValueError(f"{host}: incomplete P3b schedule")
        rows.extend(measured)
        for source in (path, staged):
            copy = raw_output / source.name
            shutil.copyfile(source, copy)
            inputs[str(copy.relative_to(destination))] = pin(copy.read_bytes())
    if not (read(work / "p3b-reservation-reserve.json")["action"] == "reserve"
            and read(work / "p3b-reservation-release.json")["action"] == "release"
            and "failed=0" in (work / "p3b-release.log").read_text()
            and "unreachable=0" in (work / "p3b-release.log").read_text()):
        raise ValueError("the P3b reservation closure did not verify")
    for source, target in (("p3b-reservation-reserve.json", "reservation_open.json"),
                           ("p3b-reservation-release.json", "reservation_close.json"),
                           ("p3b-release.log", "reservation_close.log")):
        shutil.copyfile(work / source, output / target)
    timings = micro_summary(rows)
    write(output / "arms.json", {"rows": rows})
    write(output / "summary.json", {"rows": timings, "inputs_sha256": inputs})
    lines = ["# P3b micro-benchmarks", "",
             "Times are in nanoseconds per operation. Each cell gives median (IQR) across arm medians.",
             "The paired deltas in the JSON use the adjacent OFF reference.",
             "Outside-scope qualification uses zero native operational records in every enabled channel. "
             "The archive still retains process and exec context and health records.", "",
             "| Host | Operation | OFF | DEFAULT in scope | DEFAULT outside scope | FULL in scope |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    table = {(row["host"], row["operation"], row["profile"]): row for row in timings}
    for host, op in sorted({(row["host"], row["operation"]) for row in timings}):
        stats = [table[host, op, profile]["fully_clean_arms_ns"]
                 for profile in ("off", "default", "default-outside", "full")]
        cells = [f"{stat['median']:.1f} ({stat['iqr']:.1f})" if stat and stat["iqr"] is not None
                 else "Unavailable" for stat in stats]
        lines.append("| " + " | ".join([host, op, *cells]) + " |")
    (output / "summary.md").write_text("\n".join(lines) + "\n")
    if any((row["fully_clean_arms_ns"] or {}).get("n", 0) < 5
           for row in timings if row["profile"] in {"off", "default", "default-outside", "full"}):
        raise ValueError("P3b lacks five qualified repetitions for at least one operation and profile")
    return rows


def freeze(work: Path, destination: Path, prior: Path) -> None:
    candidate_path = destination / "release_candidate.json"
    candidate = read(candidate_path)
    candidate_pin = pin(candidate_path.read_bytes())
    qualification = read(destination / "qualification.json")
    outcomes = read(destination / "outcome_comparison.json")
    recheck = read(destination / "recheck.json")
    comparison = read(destination / "diff.json")
    replay = read(destination / "admission_replay.json")
    capacity = read(destination / "disk_capacity.json")
    attempts = read(destination / "live_attempts/attempts.json")["rows"]
    accepted = {row["slot"]: row for row in attempts if row["action"] == "accept"}
    if (not qualification["qualified"] or qualification["candidate_sha256"] != candidate_pin
            or not outcomes["primary_pass"] or recheck["slots"] != 25
            or len(replay["rows"]) != 20 or replay["rerun_slots"]
            or set(accepted) != {f"s3-{index:02}" for index in range(1, 6)}
            or not capacity["all_hosts_above_spool_reserve"] or not capacity["default_fits_shared_archive"]
            or pin(V3.read_bytes()) != V3_SHA256):
        raise ValueError("the F2 qualification, preserved cohort, storage or contract gate failed")
    current_slurm = destination / "slurm_conf_current.json"
    current = read(current_slurm)
    original_slurm = destination / "slurm_conf_sha256.json"
    if (current["original_change_sha256"] != pin(original_slurm.read_bytes())
            or len(current["rows"]) != 19 or not all(row["same_after_contain"] for row in current["rows"])):
        raise ValueError("the live Slurm configuration differs from the verified Contain deployment")
    rows = publish_p3b(work, destination, candidate["runtime_sha256"])
    old_release = read(prior / "release.json")
    previous_captures = read(prior / "qualification.json")["captures"]
    by_host = {host: row["release"]["artifacts"] for host, row in qualification["captures"].items()
               if "release" in row}
    for host, release_artifacts in by_host.items():
        known = dict(previous_captures[host]["release"]["artifacts"], **{"runtime.pyz": candidate["runtime_sha256"]})
        if release_artifacts != known:
            raise ValueError(f"{host}: qualification changed a native artifact")
    login = qualification["captures"]["white-lion-login"]
    artifacts = login["release"]["artifacts"]
    bundle = destination / "release_bundle"
    bundle.mkdir(exist_ok=True)
    shutil.copyfile(work / "runtime.pyz", bundle / "runtime.pyz")
    shutil.copyfile(prior / "release_bundle/observer.so", bundle / "observer.so")
    bundle_pins = {name: pin((bundle / name).read_bytes()) for name in ("runtime.pyz", "observer.so")}
    if (bundle_pins["runtime.pyz"] != candidate["runtime_sha256"]
            or any(artifacts[name] != digest for name, digest in bundle_pins.items())
            or {k: v for k, v in artifacts.items() if k != "runtime.pyz"} != {
                k: v for k, v in old_release["native_artifacts_sha256"].items() if k != "runtime.pyz"}
            or set(login["cadence"]["nominal_milliseconds"].values()) != {100}):
        raise ValueError("the native artifacts or capture settings differ")
    manifest = destination / "release.json"
    write(manifest, dict(old_release, **candidate, candidate_sha256=candidate_pin,
                         predecessor_release_sha256=pin((prior / "release.json").read_bytes()),
                         native_artifacts_sha256=artifacts, native_artifacts_by_canary_host=by_host,
                         release_bundle_sha256=bundle_pins,
                         current_slurm_conf_sha256=pin(current_slurm.read_bytes()),
                         dependency_policy="e1-bound-submission-and-slurm-script-digest"))
    release = pin(manifest.read_bytes())
    plans = dict(read(prior / "rebound_designs.json"), release_sha256=release)
    write(destination / "rebound_designs.json", plans)
    for name in ("e2b_design.md", "hermes_overhead_design.md"):
        design = (prior / name).read_text().split("\n## Stage F release binding\n", 1)[0].rstrip()
        (destination / name).write_text(
            design + "\n\n## Stage F2 release binding\n\n"
            f"Release SHA-256 `{release}`. The experiment remains prepared and unstarted. "
            "[Frozen release](release.json)\n")
    summary = (
        "# Stage F2 dependency admission\n\n"
        "The three-job canary matched both cleared decisions to submission evidence. All five S3 reruns passed "
        "the frozen outcomes and closed delivery without the pause. The other 20 slots replayed identically. "
        f"The secondary comparison found {len(comparison['secondary_differences'])} canonical differences. "
        "[Canary](qualification.json) · [Attempts](live_attempts/attempts.md) · "
        "[Offline replay](admission_replay.md) · [Outcomes](outcome_comparison.json) · [Diff](diff.json)\n\n"
        f"P3b recorded {len(rows)} arms across node1 and node2. "
        f"{sum(row['qualified'] for row in rows)} passed the micro-benchmark checks. "
        "[P3b timings](p3b/summary.md) · [Archive and spool check](disk_capacity.md) · "
        "[S3 resource identity](s3_resource_identity.md)\n\n"
        "E2b and Hermes are bound to the frozen release and await review. "
        "[E2b design](e2b_design.md) · [Hermes design](hermes_overhead_design.md)\n"
    )
    (destination / "summary.md").write_text(summary)
    receipt = destination / "receipt.json"
    write(receipt, dict(status="qualified", release_sha256=release, contract_sha256=V3_SHA256, scope_slots=25,
        retained_stage_f_slots=20, fresh_s3_slots=5, p3b_arms=len(rows), e2b_run=False, hermes_replay_run=False,
        outputs_sha256={str(path.relative_to(destination)):pin(path.read_bytes())
                        for path in sorted(destination.rglob("*")) if path.is_file() and path != receipt}))


if __name__ == "__main__":
    freeze(*(Path(value) for value in sys.argv[1:]))
