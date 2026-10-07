"""Ordinary-user command for preparing one immutable v0.2 identity pilot."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from .pilot_batch_artifact_v02 import PilotBatchArtifactV02Configuration
from .pilot_preparation import (
    PilotPreparationConfiguration,
    PilotPreparationError,
    build_pilot_preparation,
)
from .storage.pilot_preparation_store import (
    PilotPreparationSources,
    PilotPreparationStoreError,
    materialize_pilot_preparation,
    verify_materialized_pilot_preparation,
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ambit-prepare-identity-pilot-v02")
    parser.add_argument("--run-parent", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--cluster-name", required=True)
    parser.add_argument("--submitter-uid", required=True, type=int)
    parser.add_argument("--eligible-node", required=True, action="append")
    for name in ("gate", "sif", "input", "harness", "collector", "bpf-object"):
        parser.add_argument(f"--{name}-source", required=True, type=Path)
        parser.add_argument(f"--{name}-sha256", required=True)
    parser.add_argument("--witness-sha256", required=True)
    parser.add_argument("--invocation-ordinal", type=int, default=1)
    for name in ("python-interpreter", "scontrol", "sacct", "bpftool"):
        parser.add_argument(f"--{name}-path", required=True, type=Path)
        parser.add_argument(f"--{name}-sha256", required=True)
    parser.add_argument("--poll-milliseconds", type=int, default=250)
    parser.add_argument("--job-ready-timeout-seconds", type=int, default=300)
    parser.add_argument("--workflow-timeout-seconds", type=int, default=900)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = _parser().parse_args(argv)
    run_root = arguments.run_parent / arguments.run_id
    qualified = run_root / "qualified"
    staging = Path("/var/lib/ambit/pilot/staging") / arguments.run_id
    try:
        configuration = PilotPreparationConfiguration(
            batch=PilotBatchArtifactV02Configuration(
                run_id=arguments.run_id,
                nonce=arguments.nonce,
                cluster_name=arguments.cluster_name,
                coordination_root=run_root / "coordination",
                run_root=run_root,
                batch_script_path=run_root / "input/pilot.sbatch",
                gate_executable=qualified / "ambit-pilot-gate-v01",
                gate_sha256=arguments.gate_sha256,
                sif_path=qualified / "pilot-csv-summary-witness-v02.sif",
                sif_sha256=arguments.sif_sha256,
                witness_sha256=arguments.witness_sha256,
                invocation_ordinal=arguments.invocation_ordinal,
                input_path=qualified / "input_v01.csv",
                input_sha256=arguments.input_sha256,
                output_directory=run_root / "workload-output",
            ),
            expected_submitter_uid=arguments.submitter_uid,
            eligible_nodes=tuple(sorted(arguments.eligible_node)),
            staging_root=staging,
            evidence_root=Path("/var/lib/ambit/pilot/evidence") / arguments.run_id,
            harness_sha256=arguments.harness_sha256,
            python_interpreter_path=arguments.python_interpreter_path,
            python_interpreter_sha256=arguments.python_interpreter_sha256,
            collector_sha256=arguments.collector_sha256,
            bpf_object_sha256=arguments.bpf_object_sha256,
            scontrol_path=arguments.scontrol_path,
            scontrol_sha256=arguments.scontrol_sha256,
            sacct_path=arguments.sacct_path,
            sacct_sha256=arguments.sacct_sha256,
            bpftool_path=arguments.bpftool_path,
            bpftool_sha256=arguments.bpftool_sha256,
            poll_interval_milliseconds=arguments.poll_milliseconds,
            job_ready_timeout_seconds=arguments.job_ready_timeout_seconds,
            workflow_timeout_seconds=arguments.workflow_timeout_seconds,
        )
        prepared = build_pilot_preparation(configuration)
        files = materialize_pilot_preparation(
            configuration,
            PilotPreparationSources(
                gate=arguments.gate_source,
                sif=arguments.sif_source,
                input_file=arguments.input_source,
                harness=arguments.harness_source,
                collector=arguments.collector_source,
                bpf_object=arguments.bpf_object_source,
            ),
        )
        verify_materialized_pilot_preparation(configuration)
    except (PilotPreparationError, PilotPreparationStoreError) as exc:
        print(f"ambit-prepare-identity-pilot-v02: {exc}", file=sys.stderr)
        return 1
    print(f"run_root={files.run_root}")
    print(f"ansible_source={files.ansible_harness.parent}")
    print(f"batch_plan_sha256={prepared.batch.plan_sha256}")
    print(f"deployment_plan_sha256={prepared.deployment_plan_sha256}")
    print("lifecycle=v0.2")
    print("verification=pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
