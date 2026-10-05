"""Canonical codecs for pilot harness preflight evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPathObservation,
    PilotHarnessPreflightDisposition,
    PilotHarnessPreflightFailureCode,
    PilotHarnessPreflightObservation,
    PilotHarnessPreflightResult,
    PilotHarnessPreflightValidationError,
)
from ..pilot_harness_preflight_evidence import (
    PILOT_HARNESS_CLUSTER_PROBE_SCHEMA_V01,
    PilotHarnessClusterProbeMetadata,
)


PILOT_HARNESS_PREFLIGHT_OBSERVATION_SCHEMA_V01 = (
    "ambit.pilot-harness-preflight-observation/v0.1"
)
PILOT_HARNESS_PREFLIGHT_RESULT_SCHEMA_V01 = (
    "ambit.pilot-harness-preflight-result/v0.1"
)


class PilotHarnessPreflightEvidenceDecodeError(ValueError):
    """Raised when bytes are not one exact canonical preflight record."""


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


def _exact(value: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != fields:
        raise PilotHarnessPreflightEvidenceDecodeError(
            f"{name} contains missing or unknown fields"
        )
    return value


def _path_data(value: PilotHarnessPathObservation) -> dict[str, object]:
    return {
        "kind": value.kind.value,
        "mode": value.mode,
        "owner_uid": value.owner_uid,
        "path": str(value.path),
        "sha256": value.sha256,
    }


def _decode_path(value: object) -> PilotHarnessPathObservation:
    item = _exact(value, {"kind", "mode", "owner_uid", "path", "sha256"}, "path")
    return PilotHarnessPathObservation(
        path=Path(item["path"]),
        kind=PilotHarnessPathKind(item["kind"]),
        owner_uid=item["owner_uid"],
        mode=item["mode"],
        sha256=item["sha256"],
    )


def encode_pilot_harness_preflight_observation(
    value: PilotHarnessPreflightObservation,
) -> bytes:
    if not isinstance(value, PilotHarnessPreflightObservation):
        raise TypeError("value must be a PilotHarnessPreflightObservation")
    return _canonical(
        {
            "artifacts": [_path_data(item) for item in value.artifacts],
            "batch_plan": _path_data(value.batch_plan),
            "boot_id": value.boot_id,
            "cgroup_filesystem": value.cgroup_filesystem,
            "cluster_name": value.cluster_name,
            "cluster_probe_status": value.cluster_probe_status.value,
            "coordination_root": _path_data(value.coordination_root),
            "deployment_plan_sha256": value.deployment_plan_sha256,
            "effective_uid": value.effective_uid,
            "evidence_parent": _path_data(value.evidence_parent),
            "evidence_root": _path_data(value.evidence_root),
            "kernel_btf": _path_data(value.kernel_btf),
            "kernel_release": value.kernel_release,
            "node_name": value.node_name,
            "schema_version": PILOT_HARNESS_PREFLIGHT_OBSERVATION_SCHEMA_V01,
        }
    )


_OBSERVATION_FIELDS = {
    "artifacts",
    "batch_plan",
    "boot_id",
    "cgroup_filesystem",
    "cluster_name",
    "cluster_probe_status",
    "coordination_root",
    "deployment_plan_sha256",
    "effective_uid",
    "evidence_parent",
    "evidence_root",
    "kernel_btf",
    "kernel_release",
    "node_name",
    "schema_version",
}


def decode_pilot_harness_preflight_observation(
    payload: bytes,
) -> PilotHarnessPreflightObservation:
    item = _load(payload, _OBSERVATION_FIELDS, "preflight observation")
    if item["schema_version"] != PILOT_HARNESS_PREFLIGHT_OBSERVATION_SCHEMA_V01:
        raise PilotHarnessPreflightEvidenceDecodeError("observation schema is invalid")
    artifacts = item["artifacts"]
    if not isinstance(artifacts, list):
        raise PilotHarnessPreflightEvidenceDecodeError("artifacts must be a list")
    try:
        result = PilotHarnessPreflightObservation(
            deployment_plan_sha256=item["deployment_plan_sha256"],
            effective_uid=item["effective_uid"],
            node_name=item["node_name"],
            boot_id=item["boot_id"],
            cluster_probe_status=PilotHarnessClusterProbeStatus(
                item["cluster_probe_status"]
            ),
            cluster_name=item["cluster_name"],
            cgroup_filesystem=item["cgroup_filesystem"],
            kernel_release=item["kernel_release"],
            kernel_btf=_decode_path(item["kernel_btf"]),
            batch_plan=_decode_path(item["batch_plan"]),
            coordination_root=_decode_path(item["coordination_root"]),
            evidence_root=_decode_path(item["evidence_root"]),
            evidence_parent=_decode_path(item["evidence_parent"]),
            artifacts=tuple(_decode_path(entry) for entry in artifacts),
        )
    except (PilotHarnessPreflightValidationError, TypeError, ValueError) as exc:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "preflight observation is invalid"
        ) from exc
    if encode_pilot_harness_preflight_observation(result) != payload:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "preflight observation is not canonical"
        )
    return result


def encode_pilot_harness_cluster_probe_metadata(
    value: PilotHarnessClusterProbeMetadata,
) -> bytes:
    if not isinstance(value, PilotHarnessClusterProbeMetadata):
        raise TypeError("value must be a PilotHarnessClusterProbeMetadata")
    return _canonical(
        {
            "argv": list(value.argv),
            "exit_code": value.exit_code,
            "schema_version": value.schema_version,
            "status": value.status.value,
            "stderr_relative_path": value.stderr_relative_path,
            "stderr_sha256": value.stderr_sha256,
            "stderr_size_bytes": value.stderr_size_bytes,
            "stdout_relative_path": value.stdout_relative_path,
            "stdout_sha256": value.stdout_sha256,
            "stdout_size_bytes": value.stdout_size_bytes,
            "timeout_seconds": value.timeout_seconds,
        }
    )


_PROBE_FIELDS = {
    "argv",
    "exit_code",
    "schema_version",
    "status",
    "stderr_relative_path",
    "stderr_sha256",
    "stderr_size_bytes",
    "stdout_relative_path",
    "stdout_sha256",
    "stdout_size_bytes",
    "timeout_seconds",
}


def decode_pilot_harness_cluster_probe_metadata(
    payload: bytes,
) -> PilotHarnessClusterProbeMetadata:
    item = _load(payload, _PROBE_FIELDS, "cluster probe")
    argv = item["argv"]
    if not isinstance(argv, list):
        raise PilotHarnessPreflightEvidenceDecodeError("probe argv must be a list")
    try:
        result = PilotHarnessClusterProbeMetadata(
            status=PilotHarnessClusterProbeStatus(item["status"]),
            argv=tuple(argv),
            timeout_seconds=item["timeout_seconds"],
            exit_code=item["exit_code"],
            stdout_relative_path=item["stdout_relative_path"],
            stdout_size_bytes=item["stdout_size_bytes"],
            stdout_sha256=item["stdout_sha256"],
            stderr_relative_path=item["stderr_relative_path"],
            stderr_size_bytes=item["stderr_size_bytes"],
            stderr_sha256=item["stderr_sha256"],
            schema_version=item["schema_version"],
        )
    except (TypeError, ValueError) as exc:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "cluster probe metadata is invalid"
        ) from exc
    if encode_pilot_harness_cluster_probe_metadata(result) != payload:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "cluster probe metadata is not canonical"
        )
    return result


def encode_pilot_harness_preflight_result(
    value: PilotHarnessPreflightResult,
) -> bytes:
    if not isinstance(value, PilotHarnessPreflightResult):
        raise TypeError("value must be a PilotHarnessPreflightResult")
    return _canonical(
        {
            "boot_id": value.boot_id,
            "deployment_plan_sha256": value.deployment_plan_sha256,
            "disposition": value.disposition.value,
            "failure_codes": [code.value for code in value.failure_codes],
            "kernel_btf_sha256": value.kernel_btf_sha256,
            "kernel_release": value.kernel_release,
            "node_name": value.node_name,
            "schema_version": PILOT_HARNESS_PREFLIGHT_RESULT_SCHEMA_V01,
        }
    )


_RESULT_FIELDS = {
    "boot_id",
    "deployment_plan_sha256",
    "disposition",
    "failure_codes",
    "kernel_btf_sha256",
    "kernel_release",
    "node_name",
    "schema_version",
}


def decode_pilot_harness_preflight_result(payload: bytes) -> PilotHarnessPreflightResult:
    item = _load(payload, _RESULT_FIELDS, "preflight result")
    failures = item["failure_codes"]
    if not isinstance(failures, list):
        raise PilotHarnessPreflightEvidenceDecodeError(
            "failure_codes must be a list"
        )
    try:
        result = PilotHarnessPreflightResult(
            disposition=PilotHarnessPreflightDisposition(item["disposition"]),
            failure_codes=tuple(
                PilotHarnessPreflightFailureCode(code) for code in failures
            ),
            deployment_plan_sha256=item["deployment_plan_sha256"],
            node_name=item["node_name"],
            boot_id=item["boot_id"],
            kernel_release=item["kernel_release"],
            kernel_btf_sha256=item["kernel_btf_sha256"],
        )
    except (PilotHarnessPreflightValidationError, TypeError, ValueError) as exc:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "preflight result is invalid"
        ) from exc
    if encode_pilot_harness_preflight_result(result) != payload:
        raise PilotHarnessPreflightEvidenceDecodeError(
            "preflight result is not canonical"
        )
    return result


def _load(payload: bytes, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        decoded: Any = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessPreflightEvidenceDecodeError(f"{name} JSON is invalid") from exc
    return _exact(decoded, fields, name)
