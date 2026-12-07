"""Audit the post-scenario shared-placement measurements and freeze the release."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .isc_perf_p3b import abba
from .isc_perf_p3b_report import micro_summary, read_block
from .isc_scope_acceptance import DEST, canonical_bytes, pin
from .isc_view_first_test import CONTRACT as PILOT_CONTRACT

V3 = PILOT_CONTRACT.with_name("isc_view_questions_v3.json")
V3_SHA256 = "8cae0af409436d5071481c5caf749a6f471ca20a25f5a3366b236c4635db30f4"
HOSTS = ("white-lion-node1", "white-lion-node2")


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def write(path: Path, value: object) -> None:
    path.write_bytes(canonical_bytes(value))


def finalize(root: Path, destination: Path) -> None:
    if pin(V3.read_bytes()) != V3_SHA256:
        raise ValueError("the frozen question contract differs")
    checkpoint = read(destination / "outcome_comparison.json")
    recheck = read(destination / "recheck.json")
    if not checkpoint["primary_pass"] or recheck["slots"] != 25:
        raise ValueError("the required outcome gate did not pass")
    e1 = read(destination / "qualification/contain/e1.json")
    if not e1["qualified"] or not e1["contention_verified"]:
        raise ValueError("the scoped E1 controls did not pass")

    cloud = {host: read(root / "p3b-platform" / f"{host}.nova.json")
             for host in (*HOSTS, "white-lion-node3")}
    if not (cloud[HOSTS[0]]["hostId"] != cloud[HOSTS[1]]["hostId"] == cloud["white-lion-node3"]["hostId"]):
        raise ValueError("node2 must share a guest host and node1 must be separate")
    data = []
    inputs = {}
    for host in HOSTS:
        stage = read(root / f"p3b-stage-{host}.json")
        if (stage["platform"]["hostId"] != cloud[host]["hostId"]
                or stage["platform"]["server_id"] != cloud[host]["id"]):
            raise ValueError(f"{host}: frozen platform differs from the verified placement")
        arm = root / "micro-shared-scope01" / f"{host}.tar.gz"
        rows = read_block(arm, stage)
        ordered = sorted(rows, key=lambda row: row["index"])
        if ([row["index"] for row in ordered] != list(range(len(abba())))
                or [row["mode"] for row in ordered] != abba()
                or any(row["host"] != host or row["ring_mib"] != 128 or row["placement"] != "shared"
                       for row in ordered)):
            raise ValueError(f"{host}: the complete shared-placement ABBA assignment is absent")
        data.extend(rows)
        inputs[str(arm)] = pin(arm.read_bytes())

    overhead = destination / "overhead"
    overhead.mkdir(exist_ok=True)
    write(overhead / "p3b_arms.json", {"rows": data})
    write(overhead / "p3b_summary.json", {"rows": micro_summary(data), "cloud": cloud, "inputs_sha256": inputs})

    attempts = read(destination / "attempts.json")["rows"]
    accepted = {row["slot"] for row in attempts if row["action"] == "accept"}
    if len(accepted) != 25 or any(row["action"] == "stop" for row in attempts):
        raise ValueError("the attempt ledger did not pass the fixed cohort acceptance gate")
    summary = destination / "summary.md"
    summary_text = summary.read_text().split("\n## Completed release\n", 1)[0].rstrip()
    accepted_runs = read(destination / "runs.json")["rows"]
    science_changes = [row["run_id"] for row in accepted_runs if row.get("scientific_expectation_changed")]
    failed_arms = [row for row in data if not row["qualified"]]
    steal = sum(bool(row.get("steal") and row["steal"]["above_five_percent"]) for row in data)
    summary.write_text(
        f"{summary_text}\n\n## Completed release\n\n"
        f"All 25 fixed scenario slots reproduced the frozen primary outcomes, with {len(attempts)} "
        "recorded attempts. Every accepted slot closed delivery on every assigned host. "
        f"The secondary canonical comparison {'matched' if recheck['secondary_pass'] else 'had differences'}. "
        "The comparison retains every raw answer and binding difference. "
        f"Scientific expectations changed in {len(science_changes)} accepted slots. "
        "[Runs](runs.json) · [Outcome comparison](outcome_comparison.json) · [Diff](diff.json)\n\n"
        f"P3b recorded {len(data)} ABBA arms across node1 and node2 at 100 ms. "
        f"{len(failed_arms)} arms did not qualify and {steal} exceeded 5% steal time. "
        "The arm records retain the measured operations and channel health, and the summary reports medians and IQR. "
        "[Arms](overhead/p3b_arms.json) · [Timing summary](overhead/p3b_summary.json)\n\n"
        "The frozen DEFAULT release uses a 128 MiB filesystem ring and shared placement at nice −5. "
        "E2b and the Hermes replay are prepared for review. [Release manifest](release.json)\n"
    )

    release = e1["captures"]["white-lion-login"]["release"]
    profile = release["capture_profile"]
    cadence = e1["captures"]["white-lion-login"]["cadence"]
    frozen = dict(schema="ambit.isc-scoped-release/v1", contract_sha256=V3_SHA256,
        artifacts_sha256=release["artifacts"], dns_poll_adapter_sha256=cadence["dns_adapter_sha256"],
        cadence_ms=100, filesystem_ring_bytes=128 << 20, placement="shared", collector_nice=-5,
        profile=profile["source_selection"], selective_comparison="full", scope="exact-admitted-cgroup",
        qualification_release_id=release["release_id"], launcher_sha256=cadence["launcher_sha256"],
        slurm_prolog_flags="Contain", native_notice_policy="admitted-job-only")
    if (profile["filesystem_ring_capacity_bytes"] != frozen["filesystem_ring_bytes"]
            or profile["source_selection"] != "benchmark-minus-transfer-v1"
            or set(cadence["nominal_milliseconds"].values()) != {100}):
        raise ValueError("the successfully tested configuration differs from the intended release")
    manifest = destination / "release.json"
    write(manifest, frozen)
    receipt = destination / "receipt.json"
    files = sorted(path for path in destination.rglob("*") if path.is_file() and path != receipt)
    write(receipt, dict(status="qualified", contract_sha256=V3_SHA256, release_sha256=pin(manifest.read_bytes()),
        e1_controls_qualified=True, assigned_scenario_slots=25, scenario_attempts=len(attempts),
        p3b_arms=len(data), p3b_unqualified_arms=len(failed_arms), p3b_high_steal_arms=steal, e2b_run=False,
        hermes_replay_run=False, primary_pass=True, secondary_pass=recheck["secondary_pass"],
        outputs_sha256={str(path.relative_to(destination)):pin(path.read_bytes()) for path in files}))


if __name__ == "__main__":
    finalize(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else DEST)
