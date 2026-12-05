"""Pin the witness-qualified release and prepare fresh E1 live controls."""
from __future__ import annotations

import json
from pathlib import Path
import argparse

from .isc_e1_qualification_probe import HOSTS
from .noaa_fixed_b_qualification import HISTORICAL, pin, verify_delta

STAGE = "obs-stage-isc-e1-native-001"
BASELINE = "obs-stage-20261125-traj-combined-001"
PREVIOUS_SESSION = "obs-live-worker-profiles-isc-a002"
RUN = "ambit-worker-profiles-isc-e1-native"
RETRY = RUN + "-r2"
S3 = "ambit-worker-profiles-isc-s3-e1"
P1 = "ambit-worker-profiles-isc-e1-p1"
P1_STAGE = "obs-stage-isc-p1-e1"


def freeze(root: Path, review: Path, controller: Path, run: str = RUN) -> Path:
    original_runs = {RUN: "ambit-worker-profiles-isc-e1a", RETRY: "ambit-worker-profiles-isc-e1a",
                     S3: "ambit-worker-profiles-isc-s3r1", P1: "ambit-worker-profiles-isc-e1a"}
    if run not in original_runs:
        raise ValueError("unexpected E1 control run")
    qualification = json.loads((review / "native_qualification.json").read_bytes())
    contract_pin, contract_path = (review / "contract.sha256").read_text().strip().split("  ")
    if (pin(Path(contract_path)) != contract_pin or qualification["contract_sha256"] != contract_pin
            or {row["host"] for row in qualification["hosts"] if row["passed"]} != set(HOSTS)):
        raise ValueError("contract or platform qualification differs")
    stage = P1_STAGE if run == P1 else STAGE
    baseline_stage = STAGE if run == P1 else BASELINE
    replacements = {
        "runtime.pyz": pin(root / STAGE / "runtime.pyz"),
        "successful_exec_bpf": qualification["artifact_sha256"]["successful_exec_e1.bpf.o"],
        "successful_exec_collector": qualification["artifact_sha256"]["successful_exec_e1"],
    }
    hosts = {}
    for host in sorted(HOSTS):
        baseline_path = root / f"{baseline_stage}-{host}.json"
        staged_path = root / f"{stage}-{host}.json"
        previous_path = root / f"{HISTORICAL}-{host}.json"
        activation_path = root / f"{PREVIOUS_SESSION}-{host}.json"
        baseline, staged, previous, activation = (
            json.loads(path.read_bytes()) for path in (baseline_path, staged_path, previous_path, activation_path)
        )
        if run == P1 and baseline["artifacts"]["runtime.pyz"] != replacements["runtime.pyz"]:
            raise ValueError(f"{host}: P1 runtime differs from Stage D")
        verify_delta(baseline, staged, host, replacements=replacements)
        if (activation["host"] != host or activation["session_id"] != PREVIOUS_SESSION
                or activation["release_id"] != previous["release_id"]
                or not activation["all_hosts_activated"] or activation["activation"]["rc"] != 0):
            raise ValueError(f"{host}: previous activation differs")
        hosts[host] = dict(release=staged["release_id"], manifest_sha256=pin(staged_path),
                           previous_release=previous["release_id"], previous_manifest_sha256=pin(previous_path),
                           previous_session=PREVIOUS_SESSION, previous_activation_sha256=pin(activation_path))

    source = controller.read_text(encoding="utf-8")
    old_run = f'RUN = "{original_runs[run]}"'
    if source.count(old_run) != 1:
        raise ValueError("cannot bind the control to its fresh run ID")
    source = source.replace(old_run, f'RUN = "{run}"')
    target = root / run
    target.mkdir(mode=0o700)
    control = target / "control.py"
    control.write_text(source, encoding="utf-8")
    release = dict(schema="ambit.campaign-observer-release/v1", stage=stage, previous_stage=HISTORICAL,
                   artifacts=replacements, hosts=hosts)
    plan = dict(run_id=run, stage=stage, scenario="S3" if run == S3 else "E1", contract_sha256=contract_pin,
                observer_release=release, controller_sha256=pin(control))
    if run == S3:
        live_path = review / "e1_live_qualification.json"
        live = json.loads(live_path.read_bytes())
        if not live["qualified"] or not live["contention_verified"]:
            raise ValueError("live E1 controls have not qualified the S3 run")
        plan["e1_live_qualification_sha256"] = pin(live_path)
    (target / "plan.json").write_text(json.dumps(plan, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--retry", action="store_true")
    choice.add_argument("--s3", action="store_true")
    args = parser.parse_args()
    run = S3 if args.s3 else RETRY if args.retry else RUN
    controller = "isc_s3_restart_chain.py" if args.s3 else "isc_e1a_controls.py"
    print(freeze(Path("temp"), Path("review/isc27_v4/stage_d"), Path("src/ambit") / controller, run))
