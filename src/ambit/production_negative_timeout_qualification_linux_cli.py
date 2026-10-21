"""Trusted in-allocation launcher for native N06 workload timeout."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

from .production_apptainer_launcher_linux import observe_process_start_ticks
from .production_negative_timeout_package import (
    ProductionNegativeTimeoutPackageError,
    materialize_production_negative_timeout_package,
    verify_production_negative_timeout_package,
)
from .production_seven_channel_controls import (
    ProductionSevenChannelControlsError,
    materialize_production_seven_channel_controls,
)
from .production_seven_channel_qualification_linux import (
    ProductionSevenChannelQualificationLinuxError,
    ProductionWorkloadCompletionMode,
    run_production_seven_channel_qualification,
)
from .production_seven_channel_qualification_linux_cli import (
    _invocation,
    _prepare_roots,
    _stable_digest,
    parser as seven_channel_parser,
)
from .production_slurm_step_bridge import (
    ProductionSlurmStepBridgeError,
    join_verified_production_slurm_step,
)
from .schemas.production_workload_execution import ProductionWorkloadTermination


def parser() -> argparse.ArgumentParser:
    result = seven_channel_parser()
    result.prog = "ambit-qualify-production-negative-timeout-v01"
    result.add_argument("--package-destination", required=True, type=Path)
    result.add_argument("--timeout-verifier", required=True, type=Path)
    result.add_argument("--timeout-verifier-sha256", required=True)
    return result


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    try:
        _stable_digest(
            arguments.timeout_verifier,
            arguments.timeout_verifier_sha256,
            "N06 verifier",
        )
        step = join_verified_production_slurm_step(
            arguments.step_holder_ready,
            expected_run_id=arguments.run_id,
            expected_job_id=arguments.job_id,
            expected_uid=arguments.execution_uid,
            expected_gid=arguments.execution_gid,
            expected_node_name=arguments.collector_host,
        )
        environment = dict(os.environ)
        environment["SLURM_JOB_ID"] = str(step.job_id)
        environment["SLURM_STEP_ID"] = step.step_id
        controller_pid = os.getpid()
        controller_start_ticks = observe_process_start_ticks(controller_pid)
        invocation = _invocation(
            arguments,
            environment=environment,
            controller_observed_identity=(
                f"linux-process-observed:{step.boot_id}:{controller_pid}:"
                f"{controller_start_ticks}"
            ),
            boot_id=step.boot_id,
        )
        _prepare_roots(
            arguments.coordination_root,
            arguments.barrier_root,
            execution_uid=arguments.execution_uid,
            execution_gid=arguments.execution_gid,
        )
        materialize_production_seven_channel_controls(
            coordination_root=arguments.coordination_root,
            compatibility_manifest_path=arguments.compatibility_manifest,
            expected_compatibility_manifest_sha256=(
                arguments.compatibility_manifest_sha256
            ),
            sources=invocation.controls,
        )
        configuration = replace(
            invocation.configuration,
            workload_completion_mode=ProductionWorkloadCompletionMode.HOLD_AFTER_TRUTH,
        )
        try:
            run_production_seven_channel_qualification(configuration)
        except ProductionSevenChannelQualificationLinuxError as exc:
            result = exc.result
            if str(exc) != "qualification workload execution did not succeed":
                raise
        else:
            raise ProductionNegativeTimeoutPackageError(
                "N06 workload unexpectedly completed"
            )
        if (
            result is None
            or result.workflow_state is not None
            or result.terminal.failure_codes
            or result.terminal.workload.termination
            is not ProductionWorkloadTermination.TIMED_OUT
            or result.terminal.process is None
            or result.terminal.filesystem is None
            or result.terminal.network is None
            or result.terminal.apptainer is None
            or result.terminal.slurm_handoff is None
            or (arguments.coordination_root / "workflow-state-source").exists()
            or not (
                arguments.coordination_root / "workflow-state-source.partial"
            ).is_dir()
        ):
            raise ProductionNegativeTimeoutPackageError(
                "N06 terminal result is incomplete or falsely successful"
            )
        created = materialize_production_negative_timeout_package(
            coordination_root=arguments.coordination_root,
            workload_path=arguments.workload,
            workload_sha256=arguments.workload_sha256,
            workload_timeout_seconds=arguments.workload_timeout_seconds,
            verifier_path=arguments.timeout_verifier,
            destination=arguments.package_destination,
        )
        package = verify_production_negative_timeout_package(
            arguments.package_destination,
            verifier_path=arguments.timeout_verifier,
        )
        if created != package:
            raise ProductionNegativeTimeoutPackageError(
                "created and replayed N06 packages disagree"
            )
    except (
        FileExistsError,
        OSError,
        TypeError,
        ValueError,
        RuntimeError,
        ProductionSlurmStepBridgeError,
        ProductionSevenChannelControlsError,
    ) as exc:
        print(
            f"ambit-qualify-production-negative-timeout-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    report = {
        "destination": str(package.directory),
        "cell": package.result.cell.value,
        "source": package.result.source.value,
        "observed_outcome": package.result.observed_outcome.value,
        "disposition": package.result.disposition.value,
        "run_id": package.source.run_id,
        "job_id": package.source.job_id,
        "step_id": package.source.step_id,
        "workload_timeout_seconds": package.source.workload_timeout_seconds,
        "evidence_sha256": package.result.evidence_sha256,
        "verifier_sha256": package.result.verifier_sha256,
        "manifest_sha256": hashlib.sha256(
            (package.directory / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "verification": "pass",
    }
    print(json.dumps(report, separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
