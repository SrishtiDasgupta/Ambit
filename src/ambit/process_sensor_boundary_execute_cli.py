"""Privileged production command for one frozen process-sensor boundary campaign."""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from .process_sensor_boundary_run import execute_calibration_boundary_campaign
from .process_sensor_boundary_validation import validate_calibration_boundary_artifacts
from .process_sensor_calibration_campaign_run_plan import (
    CalibrationCampaignRunPlanConfiguration,
    make_calibration_campaign_run_plan_builder,
)
from .process_sensor_calibration_linux import (
    LinuxCalibrationConfiguration,
    make_linux_calibration_executor,
)
from .process_sensor_calibration_linux_system import (
    SystemLinuxBackendConfiguration,
    SystemLinuxCalibrationBackend,
)
from .schemas.run_artifacts import VersionedReference
from .storage.json_process_sensor_boundary import read_boundary_selection
from .storage.json_process_sensor_boundary_outcome import read_boundary_outcome
from .storage.json_process_sensor_calibration import read_calibration_provenance
from .storage.json_process_sensor_calibration_campaign import (
    read_calibration_campaign_plan,
)


class BoundaryExecutionCommandError(RuntimeError):
    """Raised when the privileged command cannot safely execute the design."""


class _Clock:
    def __call__(self) -> datetime:
        return datetime.now(timezone.utc)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Execute one frozen AMBIT process-sensor boundary campaign."
    )
    parser.add_argument("design_directory", type=Path)
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--collector", required=True, type=Path)
    parser.add_argument("--bpf-object", required=True, type=Path)
    parser.add_argument("--workload", required=True, type=Path)
    parser.add_argument("--launcher", required=True, type=Path)
    parser.add_argument("--cgroup-probe", required=True, type=Path)
    parser.add_argument("--bpftool", required=True, type=Path)
    parser.add_argument("--cluster-name", default="white-lion")
    parser.add_argument("--confirm-boundary-run", action="store_true")
    return parser


def _file(path: Path, field: str) -> Path:
    resolved = path.resolve(strict=True)
    if not resolved.is_file() or path.is_symlink():
        raise BoundaryExecutionCommandError(f"{field} must be a regular file")
    return resolved


def _ref(identifier: str) -> VersionedReference:
    return VersionedReference(identifier, "0.1")


def main(argv: Sequence[str] | None = None) -> int:
    """Validate, execute, audit, and summarize one boundary campaign."""

    arguments = _parser().parse_args(argv)
    if os.geteuid() != 0:
        raise BoundaryExecutionCommandError(
            "process-sensor boundary execution requires root"
        )
    if not arguments.confirm_boundary_run:
        raise BoundaryExecutionCommandError(
            "--confirm-boundary-run is required"
        )
    design = arguments.design_directory.resolve(strict=True)
    output = arguments.output_root.resolve(strict=True)
    if not design.is_dir() or not output.is_dir():
        raise BoundaryExecutionCommandError(
            "design_directory and output_root must be directories"
        )
    collector = _file(arguments.collector, "collector")
    bpf_object = _file(arguments.bpf_object, "bpf-object")
    workload = _file(arguments.workload, "workload")
    launcher = _file(arguments.launcher, "launcher")
    cgroup_probe = _file(arguments.cgroup_probe, "cgroup-probe")
    bpftool = _file(arguments.bpftool, "bpftool")
    selection = read_boundary_selection(design / "boundary-selection.json")
    plan = read_calibration_campaign_plan(design / "campaign-plan.json")

    backend = SystemLinuxCalibrationBackend(
        SystemLinuxBackendConfiguration(
            launcher_executable=launcher,
            cgroup_probe_executable=cgroup_probe,
            bpftool_executable=bpftool,
            boot_id_path=Path("/proc/sys/kernel/random/boot_id"),
            kernel_btf_path=Path("/sys/kernel/btf/vmlinux"),
            launch_timeout_seconds=10,
        )
    )
    inventory_before = backend.bpf_inventory()
    clock = _Clock()
    run_plan_builder = make_calibration_campaign_run_plan_builder(
        CalibrationCampaignRunPlanConfiguration(
            task=_ref("process-sensor-calibration-cell"),
            contract=_ref("process-sensor-calibration-contract"),
            result_validator=_ref("process-sensor-calibration-validator"),
            decision_policy=_ref("fixed-boundary-campaign"),
            runtime_profile=_ref("white-lion-direct-root-calibration"),
            collector_version=_ref("process-lifecycle-collector"),
            workload_version=_ref("process-stress-workload"),
            launcher_version=_ref("linux-calibration-launcher"),
            cgroup_probe_version=_ref("linux-cgroup-identity-probe"),
            run_label_prefix="white_lion_boundary",
        )
    )
    executor = make_linux_calibration_executor(
        LinuxCalibrationConfiguration(
            collector_executable=collector,
            bpf_object=bpf_object,
            workload_executable=workload,
            cgroup_parent=Path("/sys/fs/cgroup"),
            cluster_name=arguments.cluster_name,
            readiness_timeout_seconds=10,
            stop_timeout_seconds=15,
            collector_version=_ref("process-lifecycle-collector"),
            validator_version=_ref("process-sensor-calibration-validator"),
        ),
        backend=backend,
        clock=clock,
    )
    final = execute_calibration_boundary_campaign(
        root=output,
        selection=selection,
        plan=plan,
        run_plan_builder=run_plan_builder,
        executor=executor,
        clock=clock,
    )
    outcome = read_boundary_outcome(final / "boundary-outcome.json")
    validate_calibration_boundary_artifacts(plan, selection, outcome)
    if backend.bpf_inventory() != inventory_before:
        raise BoundaryExecutionCommandError(
            "named BPF inventory changed across boundary execution"
        )
    for indexed in outcome.runs:
        provenance = read_calibration_provenance(
            final / indexed.relative_path / "raw/provenance.json"
        )
        if Path(provenance.target_cgroup_path).exists() or Path(
            provenance.workload_cgroup_path
        ).exists():
            raise BoundaryExecutionCommandError(
                f"calibration cgroup remains after run: {indexed.run_id}"
            )
    print(
        f"campaign={outcome.campaign_id} runs={outcome.attempted_runs} "
        f"clean={outcome.clean_runs} "
        f"detected-incomplete={outcome.detected_incomplete_runs} "
        f"unqualified={outcome.unqualified_runs}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
