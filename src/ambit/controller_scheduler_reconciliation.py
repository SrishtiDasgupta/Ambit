"""Trusted controller attribution joined to independently reconciled scheduler evidence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_process_capture import _launch_source, _manifest
from .controller_process_projection import _digest, verify_controller_process_projection
from .controller_scheduler_operation_binding import (
    ControllerSchedulerOperationBindingResult, _content, bind_controller_scheduler_operation,
    derive_controller_scheduler_authority_bindings,
)
from .controller_scheduler_operation_linux import verify_controller_scheduler_operation_package
from .identifiers import RawEvidenceReference, canonical_record_id
from .pilot_task_process_projection import ProjectionEndpointBindingStatus
from .process_channel_capture_run import _read
from .schemas.controller_scheduler_operation import CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02
from .schemas.controller_scheduler_operation_binding import ControllerSchedulerOperationBindingStatus
from .slurm_reconciliation_source_replay import verify_slurm_source_binding
from .storage.json_authority_operation_binding_support import encode_authority_operation_binding_support_set
from .storage.json_authority_operation_bindings import encode_authority_operation_binding_set
from .storage.json_controller_scheduler_operation_binding import encode_controller_scheduler_operation_binding
from .storage.json_pilot_task_process_projection import decode_pilot_task_process_projection
from .storage.jsonl_canonical_records import encode_canonical_record


_INPUT = "ambit.controller-scheduler-reconciliation-input/v0.2"
_SCHEMA = "ambit.controller-scheduler-reconciliation/v0.2"
_PRODUCER = "ambit-controller-scheduler-reconciliation"
_FILES = {"source-binding.json", "assessment.json", "binding.json", "operation.jsonl",
          "authority-operation-bindings.json", "authority-operation-binding-support.json"}
_SOURCE_FIELDS = {"schema_version", "controller_projection", "controller_projection_manifest_sha256",
                  "projection_runtime_sha256", "capture_runtime_sha256", "gateway", "gateway_manifest_sha256",
                  "slurm_reconciliation", "slurm_result_sha256", "slurm_report_sha256",
                  "slurm_sources", "slurm_sources_sha256",
                  "normalizer_path", "normalizer_sha256", "runtime_sha256"}


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _trusted_tree(store: ControllerCaptureStore, root: Path, expected: str | None = None) -> bytes:
    store._directory(root)
    manifest = _manifest(root, store.trusted_uid)
    if expected is not None:
        marker = store._read(root / "SHA256SUMS")
        if marker != manifest or _sha(marker) != expected:
            raise ValueError("scheduler source manifest digest disagrees")
    return manifest


def _attribution_reason(observation, summary, projection, rows) -> tuple[str | None, str | None]:
    """Require an enrolled root and a directly witnessed gateway child lifetime.

    A fork-relative parent is not upgraded to an independently enrolled start-ticks
    identity. Such parent topologies remain unresolved in this representation.
    """
    if observation.run_id != summary["run_id"]:
        raise ValueError("controller and scheduler run identities disagree")
    if observation.source_host != summary["source_host"]:
        return "controller-source-host-disagrees", None
    if observation.schema_version != CONTROLLER_SCHEDULER_OPERATION_SCHEMA_V02:
        return "scheduler-clock-provenance-unavailable", None
    if observation.clock_domain_id != summary["clock_domain_id"] or observation.boot_id != projection.boot_id:
        return "controller-clock-domain-disagrees", None
    expected = f"linux-process:{observation.boot_id}:{observation.controller_pid}:start:{observation.controller_process_start_ticks}"
    if expected != summary["controller_process_identity"]:
        return "controller-process-identity-unresolved", None
    memberships = {item.task_vertex_id: item for item in projection.memberships}
    root_rows = [item for item in rows if item["process_vertex_id"] == expected
                 and item["contract_task_id"] == summary["task_id"]
                 and item["task_vertex_id"] in memberships
                 and memberships[item["task_vertex_id"]].endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED]
    task_pids = {item.task_vertex_id: item.pid for item in projection.task_vertices}
    root_rows = [item for item in root_rows if task_pids[item["task_vertex_id"]] == observation.controller_pid]
    if len(root_rows) != 1:
        return "controller-task-membership-unresolved", None
    start, finish = observation.started_monotonic_ns, observation.finished_monotonic_ns
    root = root_rows[0]
    if finish is None or not root["active_from_boottime_ns"] <= start <= finish < root["active_until_boottime_ns"]:
        return "controller-attribution-interval-disagrees", None
    children = {item.child_process_vertex_id for item in projection.process_spawns
                if item.parent_process_vertex_id == expected
                and item.child_tgid == observation.gateway_pid
                and item.endpoint_binding_status is ProjectionEndpointBindingStatus.CONFIRMED}
    gateway_rows = [item for item in rows if item["process_vertex_id"] in children
                    and item["contract_task_id"] == summary["task_id"]
                    and task_pids[item["task_vertex_id"]] == observation.gateway_pid
                    and item["active_from_boottime_ns"] is not None
                    and item["active_from_boottime_ns"] <= start <= finish < item["active_until_boottime_ns"]]
    if len(gateway_rows) != 1:
        return "gateway-process-lineage-unresolved", None
    return None, gateway_rows[0]["task_vertex_id"]


def _derive(*, store: ControllerCaptureStore, source: dict[str, object]) -> tuple[dict[str, bytes], dict[str, object]]:
    if (set(source) != _SOURCE_FIELDS or source["schema_version"] != _INPUT
            or source["capture_runtime_sha256"] != store.runtime_sha256):
        raise ValueError("scheduler reconciliation source binding is invalid")
    for name in _SOURCE_FIELDS:
        if name.endswith("sha256"):
            _digest(source[name])
    paths = {}
    for name in ("controller_projection", "gateway", "slurm_reconciliation", "slurm_sources", "normalizer_path"):
        value = source[name]
        if not isinstance(value, str) or not Path(value).is_absolute() or ".." in Path(value).parts:
            raise ValueError("scheduler reconciliation source path is invalid")
        paths[name] = Path(value)
    controller, gateway_root, slurm_root = (paths[name] for name in ("controller_projection", "gateway", "slurm_reconciliation"))
    controller_tree = _trusted_tree(store, controller, source["controller_projection_manifest_sha256"])
    summary = verify_controller_process_projection(store=store, directory=controller,
        expected_manifest_sha256=source["controller_projection_manifest_sha256"], runtime_sha256=source["projection_runtime_sha256"])
    controller_input = json.loads(store._read(controller / "source-binding.json"))
    controls = store.verify(summary["run_id"])
    projection = decode_pilot_task_process_projection(_read(controller / "task-process-projection.json", "controller projection"))
    attributions = json.loads(_read(controller / "task-attributions.json", "controller task attributions"))["attributions"]
    gateway_tree = _trusted_tree(store, gateway_root, source["gateway_manifest_sha256"])
    normalizer = _read(paths["normalizer_path"], "scheduler normalizer")
    if _sha(normalizer) != source["normalizer_sha256"]:
        raise ValueError("scheduler normalizer digest disagrees")
    gateway = verify_controller_scheduler_operation_package(gateway_root, normalizer_path=paths["normalizer_path"])
    slurm_tree = _trusted_tree(store, slurm_root)
    slurm = verify_slurm_source_binding(store=store, source_binding=paths["slurm_sources"],
        expected_sha256=source["slurm_sources_sha256"])
    if slurm.directory != slurm_root:
        raise ValueError("Slurm raw-source binding selects another reconciliation")
    if slurm.result_sha256 != source["slurm_result_sha256"] or slurm.report_sha256 != source["slurm_report_sha256"]:
        raise ValueError("Slurm source digest disagrees")
    observation = gateway.observation
    reason, gateway_task = _attribution_reason(observation, summary, projection, attributions)
    result = bind_controller_scheduler_operation(observation=observation, operation=gateway.operation,
        controller_projection=projection, slurm_reconciliation=slurm.result,
        source_observation_sha256=_sha(_read(gateway_root / "observation.json", "scheduler observation")),
        source_operation_sha256=_sha(encode_canonical_record(gateway.operation)),
        source_gateway_manifest_sha256=source["gateway_manifest_sha256"],
        source_controller_projection_sha256=summary["task_process_projection_sha256"],
        source_slurm_reconciliation_sha256=slurm.result_sha256, source_slurm_reconciliation_report_sha256=slurm.report_sha256)
    if reason is not None:
        # Downgrade the result, never alter a source to manufacture disagreement.
        binding = replace(result.binding, status=ControllerSchedulerOperationBindingStatus.UNRESOLVED,
            bound_operation_record_id=gateway.operation.envelope.record_id, controller_task_vertex_id=None,
            controller_process_vertex_id=None, scheduler_cluster_identity=None, slurm_job_identity=None,
            slurm_source_snapshot_ids=(), reason=reason)
        result = ControllerSchedulerOperationBindingResult(binding, gateway.operation)
    confirmed = result.binding.status is ControllerSchedulerOperationBindingStatus.CONFIRMED
    if confirmed:
        operation = result.operation
        evidence = (*operation.envelope.raw_evidence_references,
                    RawEvidenceReference("controller-process-attribution", "sha256:" + source["controller_projection_manifest_sha256"]),
                    RawEvidenceReference("slurm-raw-source-binding", "sha256:" + source["slurm_sources_sha256"]))
        identifier = canonical_record_id(schema_version=operation.envelope.schema_version, producer_version="0.2",
                                         content=_content(operation), evidence=evidence)
        operation = replace(operation, envelope=replace(operation.envelope, record_id=identifier,
            producer_id=_PRODUCER, producer_version="0.2", raw_evidence_references=evidence))
        result = ControllerSchedulerOperationBindingResult(replace(result.binding, bound_operation_record_id=identifier), operation)
    operation_payload = encode_canonical_record(result.operation)
    bindings, supports = derive_controller_scheduler_authority_bindings(result=result, controller_projection=projection,
        source_operation_stream_sha256=_sha(operation_payload),
        source_controller_projection_sha256=summary["task_process_projection_sha256"])
    report = {"schema_version": _SCHEMA, "run_id": summary["run_id"], "status": result.binding.status.value,
              "reason": result.binding.reason, "source_host": observation.source_host,
              "clock_domain_id": result.binding.clock_domain_id,
              "controller_source_host": summary["source_host"], "controller_clock_domain_id": summary["clock_domain_id"],
              "contract_task_id": summary["task_id"] if confirmed else None,
              "controller_task_vertex_id": result.binding.controller_task_vertex_id,
              "controller_process_vertex_id": result.binding.controller_process_vertex_id,
              "gateway_task_vertex_id": gateway_task if confirmed else None,
              "slurm_job_identity": result.binding.slurm_job_identity,
              "source_operation_record_id": gateway.operation.envelope.record_id,
              "bound_operation_record_id": result.operation.envelope.record_id,
              "slurm_raw_source_replay": "pass",
              "full_workflow_qualified": False, "coverage": "enrolled-controller-scheduler-operation-only",
              "verification": "pass"}
    outputs = {"source-binding.json": _canonical(source), "assessment.json": _canonical(report),
               "binding.json": encode_controller_scheduler_operation_binding(result.binding), "operation.jsonl": operation_payload,
               "authority-operation-bindings.json": encode_authority_operation_binding_set(bindings),
               "authority-operation-binding-support.json": encode_authority_operation_binding_support_set(supports)}
    # The launch configuration is deliberately retained by reference, not copied
    # into the projection. Recheck that private control without exporting its data.
    _launch_source(store, Path(controller_input["process_capture"]))
    if (controller_tree != _trusted_tree(store, controller, source["controller_projection_manifest_sha256"])
            or gateway_tree != _trusted_tree(store, gateway_root, source["gateway_manifest_sha256"])
            or slurm_tree != _trusted_tree(store, slurm_root)
            or slurm != verify_slurm_source_binding(store=store, source_binding=paths["slurm_sources"],
                expected_sha256=source["slurm_sources_sha256"])
            or controls != store.verify(summary["run_id"])
            or normalizer != _read(paths["normalizer_path"], "scheduler normalizer")):
        raise ValueError("scheduler reconciliation sources changed during derivation")
    return outputs, report


def materialize_controller_scheduler_reconciliation(*, store: ControllerCaptureStore, controller_projection: Path,
        controller_projection_manifest_sha256: str, projection_runtime_sha256: str, gateway: Path,
        gateway_manifest_sha256: str, slurm_reconciliation: Path, slurm_result_sha256: str, slurm_report_sha256: str,
        slurm_sources: Path, slurm_sources_sha256: str,
        normalizer_path: Path, runtime_sha256: str, destination: Path) -> dict[str, object]:
    """Publish a fresh boundary; all inputs are independently pinned and replayed."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    source = {"schema_version": _INPUT, "controller_projection": str(controller_projection),
              "controller_projection_manifest_sha256": controller_projection_manifest_sha256,
              "projection_runtime_sha256": projection_runtime_sha256, "capture_runtime_sha256": store.runtime_sha256,
              "gateway": str(gateway), "gateway_manifest_sha256": gateway_manifest_sha256,
              "slurm_reconciliation": str(slurm_reconciliation), "slurm_result_sha256": slurm_result_sha256,
              "slurm_sources": str(slurm_sources), "slurm_sources_sha256": slurm_sources_sha256,
              "slurm_report_sha256": slurm_report_sha256, "normalizer_path": str(normalizer_path),
              "normalizer_sha256": _sha(_read(normalizer_path, "scheduler normalizer")), "runtime_sha256": runtime_sha256}
    outputs, report = _derive(store=store, source=source)
    destination.mkdir(mode=0o700)
    for name, payload in sorted(outputs.items()):
        store._write(destination / name, payload)
    marker = _manifest(destination, store.trusted_uid)
    store._write(destination / "SHA256SUMS", marker)
    store._sync_directories(destination, destination.parent)
    return {**report, "manifest_sha256": _sha(marker)}


def verify_controller_scheduler_reconciliation(*, store: ControllerCaptureStore, directory: Path,
        expected_manifest_sha256: str, runtime_sha256: str) -> dict[str, object]:
    """Reconstruct the attribution decision, canonical operation and authority support."""
    _digest(expected_manifest_sha256)
    marker = _trusted_tree(store, directory, expected_manifest_sha256)
    if {path.name for path in directory.iterdir()} != _FILES | {"SHA256SUMS"}:
        raise ValueError("scheduler reconciliation boundary is incomplete")
    payload = store._read(directory / "source-binding.json")
    source = json.loads(payload)
    if not isinstance(source, dict) or _canonical(source) != payload or source.get("runtime_sha256") != runtime_sha256:
        raise ValueError("scheduler reconciliation implementation binding disagrees")
    outputs, report = _derive(store=store, source=source)
    if any(_read(directory / name, "scheduler derived payload") != value for name, value in outputs.items()):
        raise ValueError("scheduler reconciliation semantic replay disagrees")
    if marker != _trusted_tree(store, directory, expected_manifest_sha256):
        raise ValueError("scheduler reconciliation changed during replay")
    return {**report, "manifest_sha256": expected_manifest_sha256}
