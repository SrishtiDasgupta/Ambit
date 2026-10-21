"""Trusted in-allocation launcher for native N05 pre-release cancellation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .production_apptainer_launcher_linux import observe_process_start_ticks
from .production_negative_cancellation_accounting import (
    ProductionNegativeCancellationAccountingConfiguration,
    observe_production_negative_cancellation_accounting,
)
from .production_negative_cancellation_linux import (
    ProductionNegativeCancellationConfiguration,
    ProductionNegativeCancellationControllerTransition,
    execute_production_negative_cancellation,
)
from .production_negative_cancellation_package import (
    ProductionNegativeCancellationPackage,
    ProductionNegativeCancellationPackageError,
    materialize_production_negative_cancellation_package,
    verify_production_negative_cancellation_package,
)
from .production_seven_channel_activation_linux import (
    activate_production_seven_channel_native_lifecycle,
)
from .production_seven_channel_controls import (
    ProductionSevenChannelControlsError,
    materialize_production_seven_channel_controls,
)
from .production_seven_channel_lifecycle_linux import (
    ProductionSevenChannelLiveInputs,
    abort_production_seven_channel_pre_release,
)
from .production_seven_channel_qualification_linux_cli import (
    _invocation,
    _prepare_roots,
    _stable_digest,
    parser as seven_channel_parser,
)
from .production_slurm_step_bridge import (
    LinuxProductionSlurmStepBridgeSystem,
    ProductionSlurmStepBridgeError,
    join_verified_production_slurm_step_for_cancellation,
    leave_verified_production_slurm_step,
)
from .slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandTimedOut,
)


def parser() -> argparse.ArgumentParser:
    result = seven_channel_parser()
    result.prog = "ambit-qualify-production-negative-cancellation-v01"
    result.add_argument("--scancel", required=True, type=Path)
    result.add_argument("--scancel-sha256", required=True)
    result.add_argument("--sacct", required=True, type=Path)
    result.add_argument("--sacct-sha256", required=True)
    result.add_argument("--slurm-version", required=True)
    result.add_argument("--cancellation-source", required=True, type=Path)
    result.add_argument("--package-destination", required=True, type=Path)
    result.add_argument("--cancellation-verifier", required=True, type=Path)
    result.add_argument("--cancellation-verifier-sha256", required=True)
    result.add_argument("--accounting-attempts", type=int, default=30)
    result.add_argument("--accounting-retry-seconds", type=float, default=1.0)
    return result


def _runner(argv: tuple[str, ...], timeout_seconds: int) -> SlurmCommandResult:
    try:
        completed = subprocess.run(
            argv,
            check=False,
            capture_output=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        raise SlurmCommandTimedOut(
            exc.stdout if isinstance(exc.stdout, bytes) else b"",
            exc.stderr if isinstance(exc.stderr, bytes) else b"",
        ) from exc
    except OSError as exc:
        raise RuntimeError("Slurm command execution failed") from exc
    return SlurmCommandResult(
        completed.returncode,
        completed.stdout,
        completed.stderr,
    )


def _report(
    package: ProductionNegativeCancellationPackage,
) -> dict[str, object]:
    result = package.result
    return {
        "destination": str(package.directory),
        "source_directory": str(package.source.directory),
        "cell": result.cell.value,
        "source": result.source.value,
        "observed_outcome": result.observed_outcome.value,
        "disposition": result.disposition.value,
        "run_id": package.source.evidence.run_id,
        "job_id": package.source.evidence.job_id,
        "step_id": package.source.evidence.step_id,
        "accounting_attempts": package.source.accounting_attempts,
        "evidence_sha256": result.evidence_sha256,
        "verifier_sha256": result.verifier_sha256,
        "manifest_sha256": hashlib.sha256(
            (package.directory / "SHA256SUMS").read_bytes()
        ).hexdigest(),
        "verification": "pass",
    }


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    live: ProductionSevenChannelLiveInputs | None = None
    try:
        if (
            arguments.cancellation_source
            != arguments.coordination_root / "negative-cancellation-source"
            or arguments.accounting_attempts < 1
            or arguments.accounting_retry_seconds < 0
        ):
            raise ValueError("N05 cancellation destinations are invalid")
        _stable_digest(
            arguments.scancel,
            arguments.scancel_sha256,
            "scancel",
        )
        _stable_digest(arguments.sacct, arguments.sacct_sha256, "sacct")
        _stable_digest(
            arguments.cancellation_verifier,
            arguments.cancellation_verifier_sha256,
            "N05 verifier",
        )
        bridge_system = LinuxProductionSlurmStepBridgeSystem()
        coordinator_lease = join_verified_production_slurm_step_for_cancellation(
            arguments.step_holder_ready,
            expected_run_id=arguments.run_id,
            expected_job_id=arguments.job_id,
            expected_uid=arguments.execution_uid,
            expected_gid=arguments.execution_gid,
            expected_node_name=arguments.collector_host,
            system=bridge_system,
        )
        step = coordinator_lease.holder
        environment = dict(os.environ)
        environment["SLURM_JOB_ID"] = str(step.job_id)
        environment["SLURM_STEP_ID"] = step.step_id
        controller_pid = os.getpid()
        controller_start_ticks = observe_process_start_ticks(controller_pid)
        if (
            controller_pid != coordinator_lease.controller_pid
            or controller_start_ticks
            != coordinator_lease.controller_process_start_ticks
        ):
            raise ProductionSlurmStepBridgeError(
                "coordinator lifetime changed after step join"
            )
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
        live = activate_production_seven_channel_native_lifecycle(
            invocation.configuration.activation_template,
            invocation.configuration.runtime_template,
        )
        accounting = ProductionNegativeCancellationAccountingConfiguration(
            run_id=arguments.run_id,
            cluster_name=arguments.cluster_name,
            slurm_version=arguments.slurm_version,
            collector_host=arguments.collector_host,
            sacct_path=arguments.sacct,
            sacct_sha256=arguments.sacct_sha256,
            command_timeout_seconds=arguments.slurm_timeout_seconds,
            maximum_attempts=arguments.accounting_attempts,
            retry_interval_seconds=arguments.accounting_retry_seconds,
        )

        def leave_job_before_cancellation() -> (
            ProductionNegativeCancellationControllerTransition
        ):
            leave_verified_production_slurm_step(
                coordinator_lease,
                system=bridge_system,
            )
            return ProductionNegativeCancellationControllerTransition(
                run_id=live.ready.run_id,
                job_id=live.ready.subject.job_id,
                step_id=live.ready.subject.step_id,
                boot_id=step.boot_id,
                controller_pid=coordinator_lease.controller_pid,
                controller_process_start_ticks=(
                    coordinator_lease.controller_process_start_ticks
                ),
                source_cgroup_path=coordinator_lease.source_cgroup_path,
                joined_cgroup_path=step.cgroup_path,
                cancellation_cgroup_path=coordinator_lease.source_cgroup_path,
            )

        execute_production_negative_cancellation(
            configuration=ProductionNegativeCancellationConfiguration(
                coordination_root=arguments.coordination_root,
                barrier_root=arguments.barrier_root,
                destination=arguments.cancellation_source,
                scancel_path=arguments.scancel,
                scancel_sha256=arguments.scancel_sha256,
                command_timeout_seconds=arguments.slurm_timeout_seconds,
            ),
            live=live,
            runner=_runner,
            terminal_accounting_observer=lambda staging, job_id: (
                observe_production_negative_cancellation_accounting(
                    staging=staging,
                    job_id=job_id,
                    configuration=accounting,
                    runner=_runner,
                    sleeper=time.sleep,
                )
            ),
            controller_transition=leave_job_before_cancellation,
        )
        created = materialize_production_negative_cancellation_package(
            cancellation_source=arguments.cancellation_source,
            verifier_path=arguments.cancellation_verifier,
            destination=arguments.package_destination,
        )
        package = verify_production_negative_cancellation_package(
            directory=arguments.package_destination,
            verifier_path=arguments.cancellation_verifier,
        )
        if created != package:
            raise ProductionNegativeCancellationPackageError(
                "created and replayed N05 packages disagree"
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
        if live is not None:
            try:
                abort_production_seven_channel_pre_release(live)
            except BaseException:
                pass
        print(
            f"ambit-qualify-production-negative-cancellation-v01: {exc}",
            file=sys.stderr,
        )
        return 65
    print(json.dumps(_report(package), separators=(",", ":"), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
