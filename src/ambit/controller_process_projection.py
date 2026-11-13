"""Replayable controller process/task attribution from trusted capture sources."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import (
    _binding as _capture_binding, _launch_source, _manifest, verify_controller_process_capture,
)
from .host_process_projection import derive_host_process_projection
from .pilot_task_ancestry_normalizer import VerifiedProcessAnchor
from .process_channel_capture_run import _read as _channel_read
from .storage.json_pilot_task_ancestry import encode_pilot_task_ancestry
from .storage.json_pilot_task_process_projection import encode_pilot_task_process_projection


_INPUT = "ambit.controller-process-projection-input/v0.1"
_SUMMARY = "ambit.controller-process-projection/v0.1"
_FILES = {"source-binding.json", "task-ancestry.json", "task-process-projection.json", "task-attributions.json", "summary.json"}


def _digest(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("controller projection runtime or source digest is invalid")


def _derive(*, store: ControllerCaptureStore, process_capture: Path,
             process_capture_manifest_sha256: str, runtime_sha256: str) -> tuple[dict[str, bytes], dict[str, object]]:
    _digest(runtime_sha256)
    _digest(process_capture_manifest_sha256)
    parent = verify_controller_process_capture(store=store, directory=process_capture,
                                               expected_manifest_sha256=process_capture_manifest_sha256)
    if not parent["process_channel_clean"]:
        raise ValueError("controller process projection requires a clean source channel")
    binding_payload = store._read(process_capture / "binding.json")
    binding = json.loads(binding_payload)
    result = derive_host_process_projection(run_id=binding["run_id"], contract_task_id=binding["task_id"],
        process_payload=_channel_read(process_capture / "channel/process.jsonl", "controller process source"),
        anchor=VerifiedProcessAnchor(binding["controller_pid"], binding["controller_start_ticks"],
                                     binding["target_cgroup_id"], "trusted-controller-enrollment"),
        enrolled_boottime_ns=binding["enrolled_boottime_ns"],
        controller_finished_boottime_ns=parent["controller_finished_boottime_ns"])
    source = {"schema_version": _INPUT, "process_capture": str(process_capture),
              "process_capture_manifest_sha256": process_capture_manifest_sha256,
              "producer_runtime_sha256": store.runtime_sha256, "derivation_runtime_sha256": runtime_sha256}
    attributions = _canonical({"schema_version": "ambit.host-process-task-attribution/v0.1",
                              "run_id": binding["run_id"], "source_host": binding["source_host"],
                              "clock_domain_id": parent["clock_domain_id"],
                              "attributions": [asdict(item) for item in result.attributions]})
    confirmed = {item.task_vertex_id for item in result.attributions if item.contract_task_id is not None}
    unresolved = {item.task_vertex_id for item in result.attributions if item.contract_task_id is None}
    projection_payload = encode_pilot_task_process_projection(result.projection)
    report = {"schema_version": _SUMMARY, "run_id": binding["run_id"], "task_id": binding["task_id"],
              "status": "controller-process-and-task-attribution-derived", "verification": "pass",
              "source_host": binding["source_host"], "clock_domain_id": parent["clock_domain_id"],
              "controller_process_identity": binding["controller_process_identity"],
              "controller_exec_source_sequence": result.controller_exec_source_sequence,
              "controller_started_boottime_ns": result.controller_started_boottime_ns,
              "controller_finished_boottime_ns": parent["controller_finished_boottime_ns"],
              "confirmed_task_count": len(confirmed), "unresolved_task_count": len(unresolved),
              "process_count": len(result.projection.process_vertices),
              "exec_observation_count": len(result.projection.exec_observations),
              "process_stream_sha256": result.process_stream_sha256,
              "task_process_projection_sha256": hashlib.sha256(projection_payload).hexdigest(),
              "full_workflow_qualified": False, "coverage": "controller-process-attribution-only"}
    outputs = {"source-binding.json": _canonical(source), "task-ancestry.json": encode_pilot_task_ancestry(result.ancestry),
               "task-process-projection.json": projection_payload, "task-attributions.json": attributions,
               "summary.json": _canonical(report)}
    marker = store._read(process_capture / "SHA256SUMS")
    if (hashlib.sha256(marker).hexdigest() != process_capture_manifest_sha256
            or marker != _manifest(process_capture, store.trusted_uid)
            or binding_payload != _canonical(_capture_binding(store, binding["run_id"],
                 profile_sha256=binding["profile_sha256"], target_cgroup=Path(binding["target_cgroup_path"]),
                 target_cgroup_id=binding["target_cgroup_id"], launch_plan_sha256=_launch_source(store, process_capture)[1]))):
        raise ValueError("controller projection source or trusted controls changed during derivation")
    return outputs, report


def materialize_controller_process_projection(*, store: ControllerCaptureStore, process_capture: Path,
                                              process_capture_manifest_sha256: str, destination: Path,
                                              runtime_sha256: str) -> dict[str, object]:
    """Publish a fresh derived boundary; failed prefixes remain unsealed."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    outputs, report = _derive(store=store, process_capture=process_capture,
                              process_capture_manifest_sha256=process_capture_manifest_sha256, runtime_sha256=runtime_sha256)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(outputs.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / "SHA256SUMS", marker)
    store._sync_directories(destination, destination.parent)
    return {**report, "manifest_sha256": hashlib.sha256(marker).hexdigest()}


def verify_controller_process_projection(*, store: ControllerCaptureStore, directory: Path,
                                         expected_manifest_sha256: str, runtime_sha256: str) -> dict[str, object]:
    """Independently replay source capture, ancestry and every attribution row."""
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES | {"SHA256SUMS"}:
        raise ValueError("controller projection is not a sealed complete boundary")
    marker = store._read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller projection manifest disagrees")
    payload = store._read(directory / "source-binding.json")
    source = json.loads(payload)
    if (not isinstance(source, dict) or set(source) != {"schema_version", "process_capture", "process_capture_manifest_sha256",
                                                       "producer_runtime_sha256", "derivation_runtime_sha256"}
            or source["schema_version"] != _INPUT or source["producer_runtime_sha256"] != store.runtime_sha256
            or source["derivation_runtime_sha256"] != runtime_sha256 or _canonical(source) != payload
            or not isinstance(source["process_capture"], str)):
        raise ValueError("controller projection input or implementation binding is invalid")
    outputs, report = _derive(store=store, process_capture=Path(source["process_capture"]),
        process_capture_manifest_sha256=source["process_capture_manifest_sha256"], runtime_sha256=runtime_sha256)
    # Projection streams are bulk evidence, not the store's 1 MiB metadata files.
    # The complete-tree checks before and after this read enforce trusted custody.
    if any(_channel_read(directory / name, "controller projection payload") != value for name, value in outputs.items()):
        raise ValueError("controller projection or task attribution semantic replay disagrees")
    if marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller projection changed during replay")
    return {**report, "manifest_sha256": expected_manifest_sha256}
