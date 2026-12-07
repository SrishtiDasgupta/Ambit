"""Publish the scoped micro-benchmarks, freeze the candidate and rebind designs."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tarfile

from .isc_perf_p3b import abba
from .isc_perf_p3b_report import micro_summary, read_block
from .isc_scope_acceptance import canonical_bytes, pin
from .isc_scope_p3b_review import V3, V3_SHA256


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def write(path: Path, data: object) -> None:
    path.write_bytes(canonical_bytes(data))


def freeze(work: Path, destination: Path, prior: Path) -> None:
    candidate = read(destination / "release_candidate.json")
    candidate_pin = pin((destination / "release_candidate.json").read_bytes())
    qualification = read(destination / "qualification.json")
    outcomes = read(destination / "outcome_comparison.json")
    recheck = read(destination / "recheck.json")
    headroom = read(destination / "headroom/results.json")
    if (not qualification["qualified"] or qualification["candidate_sha256"] != candidate_pin
            or not outcomes["primary_pass"] or recheck["slots"] != 25
            or len({row["slot"] for row in headroom["rows"]}) != 25
            or pin(V3.read_bytes()) != V3_SHA256):
        raise ValueError("the candidate, frozen outcomes or headroom did not pass")
    cloud = {f"white-lion-node{i}": read(work / f"p3b-platform/white-lion-node{i}.nova.json")
             for i in (1, 2, 3)}
    if not (cloud["white-lion-node1"]["hostId"] != cloud["white-lion-node2"]["hostId"] == cloud["white-lion-node3"]["hostId"]):
        raise ValueError("the shared-host comparison differs")
    rows = []
    inputs = {}
    for host in ("white-lion-node1", "white-lion-node2"):
        path = work / f"micro-shared-scope01/{host}.tar.gz"
        stage = read(work / f"p3b-stage-{host}.json")
        if (stage["platform"]["hostId"] != cloud[host]["hostId"]
                or stage["platform"]["server_id"] != cloud[host]["id"]
                or stage["scoped_runtime_sha256"] != candidate["runtime_sha256"]):
            raise ValueError(f"{host}: staged micro-benchmark release or platform differs")
        payload = path.read_bytes()
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:gz") as archive:
            traces = [json.load(archive.extractfile(item)) for item in archive.getmembers()
                      if item.isfile() and item.name.endswith("/arm.json")]
        if len(traces) != len(abba()) or any(trace.get("scoped_runtime_sha256") != candidate["runtime_sha256"]
                                             for trace in traces):
            raise ValueError(f"{host}: the complete fixed Stage F micro assignment is absent")
        measured = sorted(read_block(path, stage), key=lambda row: row["index"])
        if [row["mode"] for row in measured] != abba() or any(
                row["ring_mib"] != 128 or row["placement"] != "shared" for row in measured):
            raise ValueError(f"{host}: the measured ABBA modes differ")
        rows.extend(measured)
        inputs[str(path)] = pin(payload)
    overhead = destination / "p3b"
    overhead.mkdir(exist_ok=True)
    reserve = work / "p3b-reservation-reserve.json"
    release_reservation = work / "p3b-reservation-release.json"
    release_log = work / "p3b-release.log"
    if (read(reserve)["action"] != "reserve" or read(release_reservation)["action"] != "release"
            or "failed=0" not in release_log.read_text() or "unreachable=0" not in release_log.read_text()):
        raise ValueError("the P3b reservation closure did not verify")
    (overhead / "reservation_open.json").write_bytes(reserve.read_bytes())
    (overhead / "reservation_close.json").write_bytes(release_reservation.read_bytes())
    (overhead / "reservation_close.log").write_bytes(release_log.read_bytes())
    write(overhead / "arms.json", {"rows": rows})
    timings = micro_summary(rows)
    write(overhead / "summary.json", {"rows": timings, "cloud": cloud, "inputs_sha256": inputs})
    if not timings or any((row["run_median_ns"] or {}).get("n", 0) < 5 for row in timings):
        raise ValueError("the P3b results lack five verified timing samples for at least one operation and profile")
    slurm = prior / "qualification/contain/slurm_conf_sha256.json"
    (destination / "slurm_conf_sha256.json").write_bytes(slurm.read_bytes())
    current_slurm = destination / "slurm_conf_current.json"
    current = read(current_slurm)
    if current["original_change_sha256"] != pin(slurm.read_bytes()) or len(current["rows"]) != 19 or not all(
            row["same_after_contain"] for row in current["rows"]):
        raise ValueError("the live Slurm configuration differs from the verified Contain deployment")
    login = qualification["captures"]["white-lion-login"]
    artifacts = login["release"]["artifacts"]
    cadence = login["cadence"]
    bundle = {name: pin((destination / "release_bundle" / name).read_bytes())
              for name in ("runtime.pyz", "observer.so")}
    if (artifacts["runtime.pyz"] != candidate["runtime_sha256"]
            or any(artifacts[name] != digest for name, digest in bundle.items())
            or set(cadence["nominal_milliseconds"].values()) != {100}):
        raise ValueError("native qualification or the exported release bundle differs")
    frozen = dict(candidate, candidate_sha256=candidate_pin, native_artifacts_sha256=artifacts,
                  dns_poll_adapter_sha256=cadence["dns_adapter_sha256"], poll_launcher_sha256=cadence["launcher_sha256"],
                  release_bundle_sha256=bundle,
                  contract_sha256=V3_SHA256, slurm_conf_sha256=pin(slurm.read_bytes()),
                  current_slurm_conf_sha256=pin(current_slurm.read_bytes()))
    manifest = destination / "release.json"
    write(manifest, frozen)
    release = pin(manifest.read_bytes())
    for name in ("e2b_design.md", "hermes_overhead_design.md"):
        binding = "The experiment is prepared and unstarted. DEFAULT uses the frozen transitive scope."
        if name == "e2b_design.md":
            binding += " FULL uses the same transitive scope and enables the network transfer channel."
        (destination / name).write_text(
            (prior / name).read_text().rstrip() + f"\n\n## Stage F release binding\n\n"
            f"Release SHA-256 `{release}`. {binding} [Frozen release](release.json)\n"
        )
    write(destination / "rebound_designs.json", dict(
        release_sha256=release,
        e2b=dict(run=False, profiles={
            "OFF": {"observer": "off"},
            "DEFAULT": {"observer": "transitive", "sources": "default"},
            "FULL": {"observer": "transitive", "sources": "full"},
        }),
        hermes_replay=dict(run=False, profiles={
            "OFF": {"observer": "off"}, "DEFAULT": {"observer": "transitive", "sources": "default"},
        }),
    ))
    history = [row for row in read(destination / "attempts.json")["rows"] if row.get("release_stage") != "F"]
    fresh = read(destination / "live_attempts/attempts.json")["rows"]
    write(destination / "attempts.json", dict(rows=[
        *(dict(row, release_stage="E") for row in history),
        *(dict(row, release_stage="F") for row in fresh),
    ]))
    attempts = destination / "attempts.md"
    attempts.write_text(attempts.read_text().split("\n## Stage F attempts\n", 1)[0].rstrip()
                        + "\n\n## Stage F attempts\n\n"
                        + (destination / "live_attempts/attempts.md").read_text().split("\n\n", 1)[1])
    summary = (
        "# Stage F transitive admission\n\n"
        "The rank-0 container continuation and three-level chain passed. The outside-session submission was "
        "flagged and excluded. The unchanged escape controls passed.\n\n"
        "The 15 accepted Stage E slots replayed with identical admission decisions, worker bindings and canonical scores. "
        f"All 25 accepted slots reproduced the frozen outcome table. The secondary canonical comparison "
        f"{'matched every row' if recheck['secondary_pass'] else 'found differences retained in the comparison'}. "
        "[Offline replay](admission_replay.md) · [Outcomes](outcome_comparison.json) · [Raw diffs](diff.json)\n\n"
        f"P3b recorded {len(rows)} arms across node1 and node2 at 100 ms. "
        f"{sum(row['qualified'] for row in rows)} arms met all qualification checks. "
        "The summary gives medians and interquartile ranges for OFF, DEFAULT and FULL. "
        "[P3b](p3b/summary.json) · [Operation-rate peaks](headroom/results.json)\n"
    )
    (destination / "summary.md").write_text(summary)
    receipt = destination / "receipt.json"
    write(receipt, dict(status="qualified", release_sha256=release, contract_sha256=V3_SHA256, scope_slots=25,
        retained_stage_e_slots=15, p3b_arms=len(rows), e2b_run=False, hermes_replay_run=False,
        outputs_sha256={str(path.relative_to(destination)):pin(path.read_bytes())
                        for path in sorted(destination.rglob("*")) if path.is_file() and path != receipt}))


if __name__ == "__main__":
    freeze(*(Path(value) for value in sys.argv[1:]))
