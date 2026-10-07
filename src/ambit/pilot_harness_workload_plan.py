"""Read the only workload that a digest-bound pilot batch plan may release."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from dataclasses import dataclass
from typing import Mapping

from .pilot_apptainer_invocation_plan import (
    PilotApptainerInvocationPlan,
    PilotApptainerInvocationPlanError,
)
from .pilot_batch_artifact import PILOT_BATCH_PLAN_SCHEMA_V01
from .pilot_batch_artifact_v02 import PILOT_BATCH_PLAN_SCHEMA_V02
from .pilot_harness_deployment_plan import PilotHarnessDeploymentPlan
from .schemas.pilot_barrier import BarrierWorkloadBinding, PilotBarrierValidationError


_FIELDS = {
    "allocation",
    "batch_script_path",
    "cluster_name",
    "coordination_root",
    "gate_sha256",
    "input_sha256",
    "job_gate_argv",
    "nonce",
    "output_directory",
    "run_id",
    "run_root",
    "sbatch_argv",
    "schema_version",
    "script_sha256",
    "sif_sha256",
    "srun_argv",
    "step_gate_argv",
    "workload_argv",
}
_FIELDS_V02 = _FIELDS | {"invocation"}
_MAX_BYTES = 1_048_576


class PilotHarnessWorkloadPlanError(RuntimeError):
    """Raised when the frozen batch plan cannot authorize one exact workload."""


@dataclass(frozen=True)
class PilotHarnessWorkloadFiles:
    input_path: Path
    output_path: Path


def _canonical(value: object) -> bytes:
    return (
        json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def _read(path: Path) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessWorkloadPlanError("batch plan is missing") from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size <= 0
        or before.st_size > _MAX_BYTES
    ):
        raise PilotHarnessWorkloadPlanError("batch plan file is unsafe")
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as handle:
        payload = handle.read(_MAX_BYTES + 1)
        after = os.fstat(handle.fileno())
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessWorkloadPlanError("batch plan changed while reading")
    return payload


def _argv(value: object, field: str) -> tuple[str, ...]:
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(item, str) or not item for item in value)
    ):
        raise PilotHarnessWorkloadPlanError(f"{field} is invalid")
    return tuple(value)


def _after_separator(argv: tuple[str, ...], field: str) -> tuple[str, ...]:
    indices = [index for index, value in enumerate(argv) if value == "--"]
    if not indices or indices[0] == len(argv) - 1:
        raise PilotHarnessWorkloadPlanError(
            f"{field} must contain a non-terminal -- separator"
        )
    return argv[indices[0] + 1 :]


def _load_plan_value(plan: PilotHarnessDeploymentPlan) -> Mapping[str, object]:
    payload = _read(plan.batch_plan_path)
    if hashlib.sha256(payload).hexdigest() != plan.batch_plan_sha256:
        raise PilotHarnessWorkloadPlanError(
            "batch plan bytes do not match the deployment plan"
        )
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessWorkloadPlanError("batch plan is not valid JSON") from exc
    if not isinstance(value, Mapping):
        raise PilotHarnessWorkloadPlanError("batch plan is not an object")
    schema = value.get("schema_version")
    expected_fields = {
        PILOT_BATCH_PLAN_SCHEMA_V01: _FIELDS,
        PILOT_BATCH_PLAN_SCHEMA_V02: _FIELDS_V02,
    }.get(schema)
    if expected_fields is None or set(value) != expected_fields:
        raise PilotHarnessWorkloadPlanError(
            "batch plan contains missing or unknown fields"
        )
    if _canonical(value) != payload:
        raise PilotHarnessWorkloadPlanError("batch plan is not canonical")
    if (
        value["run_id"] != plan.run_id
        or value["nonce"] != plan.nonce
        or value["cluster_name"] != plan.cluster_name
        or value["coordination_root"] != str(plan.coordination_root)
    ):
        raise PilotHarnessWorkloadPlanError(
            "batch plan identity differs from the deployment plan"
        )
    return value


def read_pilot_harness_workload_binding(
    plan: PilotHarnessDeploymentPlan,
) -> BarrierWorkloadBinding:
    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    value = _load_plan_value(plan)
    workload = _argv(value["workload_argv"], "workload_argv")
    step_gate = _argv(value["step_gate_argv"], "step_gate_argv")
    srun = _argv(value["srun_argv"], "srun_argv")
    job_gate = _argv(value["job_gate_argv"], "job_gate_argv")
    if (
        _after_separator(step_gate, "step_gate_argv") != workload
        or not srun[-len(step_gate) :] == step_gate
        or _after_separator(job_gate, "job_gate_argv") != srun
    ):
        raise PilotHarnessWorkloadPlanError(
            "nested gate commands do not bind the declared workload"
        )
    try:
        digest_index = step_gate.index("--sif-sha256")
    except ValueError as exc:
        raise PilotHarnessWorkloadPlanError(
            "step gate lacks the SIF digest binding"
        ) from exc
    if (
        digest_index + 1 >= len(step_gate)
        or step_gate[digest_index + 1] != value["sif_sha256"]
    ):
        raise PilotHarnessWorkloadPlanError(
            "step gate SIF digest differs from the batch plan"
        )
    try:
        return BarrierWorkloadBinding(value["sif_sha256"], workload)
    except (PilotBarrierValidationError, TypeError) as exc:
        raise PilotHarnessWorkloadPlanError(
            "batch plan workload binding is invalid"
        ) from exc


def read_pilot_harness_apptainer_invocation_plan(
    plan: PilotHarnessDeploymentPlan,
) -> PilotApptainerInvocationPlan:
    """Load the exact witness contract only from a canonical v0.2 batch plan."""

    if not isinstance(plan, PilotHarnessDeploymentPlan):
        raise TypeError("plan must be a PilotHarnessDeploymentPlan")
    value = _load_plan_value(plan)
    if value["schema_version"] != PILOT_BATCH_PLAN_SCHEMA_V02:
        raise PilotHarnessWorkloadPlanError(
            "batch plan does not declare an Apptainer invocation"
        )
    invocation = value["invocation"]
    if not isinstance(invocation, Mapping) or set(invocation) != {
        "command_argv_sha256",
        "container_coordination_root",
        "invocation_ordinal",
        "witness_sha256",
        "worker_argv",
    }:
        raise PilotHarnessWorkloadPlanError("invocation declaration is invalid")
    worker_argv = _argv(invocation["worker_argv"], "invocation.worker_argv")
    try:
        declared = PilotApptainerInvocationPlan(
            plan.run_id,
            plan.nonce,
            invocation["invocation_ordinal"],
            value["sif_sha256"],
            invocation["witness_sha256"],
            worker_argv,
        )
    except (PilotApptainerInvocationPlanError, TypeError) as exc:
        raise PilotHarnessWorkloadPlanError(
            "invocation declaration is invalid"
        ) from exc
    if (
        invocation["command_argv_sha256"] != declared.command_argv_sha256
        or invocation["container_coordination_root"] != "/ambit/coordination"
    ):
        raise PilotHarnessWorkloadPlanError(
            "invocation declaration is internally inconsistent"
        )
    workload = _argv(value["workload_argv"], "workload_argv")
    expected_tail = (
        "/opt/ambit/bin/ambit-container-witness-v01",
        "--coordination-root",
        "/ambit/coordination",
        "--run-id",
        declared.run_id,
        "--nonce",
        declared.nonce,
        "--invocation-ordinal",
        str(declared.invocation_ordinal),
        "--sif-sha256",
        declared.sif_sha256,
        "--command-argv-sha256",
        declared.command_argv_sha256,
        "--",
        *declared.worker_argv,
    )
    coordination_bind = (
        f"{plan.coordination_root}:/ambit/coordination:rw"
    )
    if (
        workload[-len(expected_tail) :] != expected_tail
        or workload.count(coordination_bind) != 1
    ):
        raise PilotHarnessWorkloadPlanError(
            "workload does not execute the declared invocation witness"
        )
    return declared


def read_pilot_harness_workload_files(
    plan: PilotHarnessDeploymentPlan,
) -> PilotHarnessWorkloadFiles:
    """Recover host task files only from the already validated workload command."""

    workload = read_pilot_harness_workload_binding(plan)
    bindings = tuple(
        workload.command_argv[index + 1]
        for index, value in enumerate(workload.command_argv[:-1])
        if value == "--bind"
    )
    inputs = [
        value.removesuffix(":/ambit/input/input.csv:ro")
        for value in bindings
        if value.endswith(":/ambit/input/input.csv:ro")
    ]
    outputs = [
        value.removesuffix(":/ambit/output:rw")
        for value in bindings
        if value.endswith(":/ambit/output:rw")
    ]
    if len(inputs) != 1 or len(outputs) != 1:
        raise PilotHarnessWorkloadPlanError(
            "workload command lacks exact input and output bindings"
        )
    input_path = Path(inputs[0])
    output_root = Path(outputs[0])
    if (
        not input_path.is_absolute()
        or not output_root.is_absolute()
        or ".." in input_path.parts
        or ".." in output_root.parts
    ):
        raise PilotHarnessWorkloadPlanError("workload host paths are unsafe")
    return PilotHarnessWorkloadFiles(input_path, output_root / "result.json")
