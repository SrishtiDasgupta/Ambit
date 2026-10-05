"""Immutable node-local storage for pilot harness preflight evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..pilot_harness_deployment_plan import (
    PilotHarnessArtifactRole,
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_bytes,
    pilot_harness_deployment_plan_sha256,
)
from ..pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPreflightObservation,
    PilotHarnessPreflightResult,
    evaluate_pilot_harness_preflight,
)
from ..pilot_harness_preflight_evidence import (
    PilotHarnessClusterProbeMetadata,
    build_pilot_harness_cluster_probe_metadata,
)
from ..pilot_harness_preflight_linux import (
    PilotHarnessClusterProbeCapture,
    PilotHarnessLinuxPreflightCapture,
)
from .json_pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlanDecodeError,
    decode_pilot_harness_deployment_plan,
)
from .json_pilot_harness_preflight import (
    PilotHarnessPreflightEvidenceDecodeError,
    decode_pilot_harness_cluster_probe_metadata,
    decode_pilot_harness_preflight_observation,
    decode_pilot_harness_preflight_result,
    encode_pilot_harness_cluster_probe_metadata,
    encode_pilot_harness_preflight_observation,
    encode_pilot_harness_preflight_result,
)


PILOT_HARNESS_PREFLIGHT_MANIFEST_SCHEMA_V01 = (
    "ambit.pilot-harness-preflight-manifest/v0.1"
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_CLUSTER_RE = re.compile(r"^ClusterName\s*=\s*([A-Za-z0-9][A-Za-z0-9._-]{0,127})$")
_PREFLIGHT_DIRECTORY = "preflight"
_PLAN_NAME = "deployment-plan.json"
_OBSERVATION_NAME = "preflight-observation.json"
_PROBE_NAME = "cluster-probe.json"
_STDOUT_NAME = "cluster-probe.stdout"
_STDERR_NAME = "cluster-probe.stderr"
_RESULT_NAME = "preflight-result.json"
_MANIFEST_NAME = "preflight-manifest.json"
_DATA_NAMES = (
    _PLAN_NAME,
    _OBSERVATION_NAME,
    _PROBE_NAME,
    _STDOUT_NAME,
    _STDERR_NAME,
    _RESULT_NAME,
)
_ALL_NAMES = (*_DATA_NAMES, _MANIFEST_NAME)
_MAX_JSON_BYTES = 1_048_576
_MAX_RAW_BYTES = 16_777_216
_CLUSTER_PROBE_TIMEOUT_SECONDS = 10


class PilotHarnessPreflightEvidenceStoreError(RuntimeError):
    """Raised when preflight evidence cannot be safely stored or verified."""


class PilotHarnessPreflightEvidenceAlreadyExistsError(
    PilotHarnessPreflightEvidenceStoreError
):
    """Raised when immutable publication would reuse an evidence root."""


@dataclass(frozen=True)
class PilotHarnessPreflightEvidenceFiles:
    root: Path
    preflight: Path
    deployment_plan: Path
    observation: Path
    probe_metadata: Path
    probe_stdout: Path
    probe_stderr: Path
    result: Path
    manifest: Path

    @property
    def evidence_files(self) -> tuple[Path, ...]:
        return (
            self.deployment_plan,
            self.observation,
            self.probe_metadata,
            self.probe_stdout,
            self.probe_stderr,
            self.result,
            self.manifest,
        )


@dataclass(frozen=True)
class VerifiedPilotHarnessPreflightEvidence:
    plan: PilotHarnessDeploymentPlan
    observation: PilotHarnessPreflightObservation
    probe_metadata: PilotHarnessClusterProbeMetadata
    cluster_probe: PilotHarnessClusterProbeCapture
    result: PilotHarnessPreflightResult


def _files(root: Path) -> PilotHarnessPreflightEvidenceFiles:
    preflight = root / _PREFLIGHT_DIRECTORY
    return PilotHarnessPreflightEvidenceFiles(
        root=root,
        preflight=preflight,
        deployment_plan=preflight / _PLAN_NAME,
        observation=preflight / _OBSERVATION_NAME,
        probe_metadata=preflight / _PROBE_NAME,
        probe_stdout=preflight / _STDOUT_NAME,
        probe_stderr=preflight / _STDERR_NAME,
        result=preflight / _RESULT_NAME,
        manifest=preflight / _MANIFEST_NAME,
    )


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


def _manifest(
    plan_sha256: str,
    disposition: str,
    payloads: dict[str, bytes],
) -> bytes:
    return _canonical(
        {
            "deployment_plan_sha256": plan_sha256,
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                    "size_bytes": len(payloads[name]),
                }
                for name in _DATA_NAMES
            ],
            "preflight_disposition": disposition,
            "schema_version": PILOT_HARNESS_PREFLIGHT_MANIFEST_SCHEMA_V01,
        }
    )


def _exists(path: Path) -> bool:
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _safe_directory(path: Path) -> None:
    try:
        metadata = path.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"evidence directory is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or stat.S_IMODE(metadata.st_mode) != 0o700
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            f"evidence directory is unsafe: {path}"
        )


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(partial, flags, 0o400)
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"cannot write preflight partial: {partial}; partial retained"
        ) from exc
    try:
        os.link(partial, path)
    except FileExistsError as exc:
        raise PilotHarnessPreflightEvidenceAlreadyExistsError(
            f"preflight file already exists: {path}; partial retained"
        ) from exc
    except OSError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"cannot publish preflight file: {path}; partial retained"
        ) from exc
    try:
        partial.unlink()
        _sync_directory(path.parent)
    except OSError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"preflight file published but sync failed: {path}"
        ) from exc


def _read(path: Path, maximum: int, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except FileNotFoundError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"preflight evidence file is missing: {path}"
        ) from exc
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or before.st_uid != os.geteuid()
        or stat.S_IMODE(before.st_mode) != 0o400
        or (before.st_size == 0 and not allow_empty)
        or before.st_size > maximum
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            f"preflight evidence file is unsafe: {path}"
        )
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise PilotHarnessPreflightEvidenceStoreError(
                f"preflight evidence changed while opening: {path}"
            )
        with os.fdopen(descriptor, "rb") as handle:
            payload = handle.read(maximum + 1)
            after = os.fstat(handle.fileno())
    except PilotHarnessPreflightEvidenceStoreError:
        raise
    except OSError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"cannot read preflight evidence: {path}"
        ) from exc
    if (
        len(payload) != before.st_size
        or len(payload) > maximum
        or (after.st_dev, after.st_ino, after.st_size)
        != (before.st_dev, before.st_ino, before.st_size)
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            f"preflight evidence changed while reading: {path}"
        )
    return payload


def _cluster_name(raw: bytes) -> str | None:
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    matches = [matched.group(1) for line in lines if (matched := _CLUSTER_RE.fullmatch(line))]
    return matches[0] if len(matches) == 1 else None


def _payloads(capture: PilotHarnessLinuxPreflightCapture) -> dict[str, bytes]:
    metadata = build_pilot_harness_cluster_probe_metadata(capture.cluster_probe)
    return {
        _PLAN_NAME: pilot_harness_deployment_plan_bytes(capture.plan),
        _OBSERVATION_NAME: encode_pilot_harness_preflight_observation(
            capture.observation
        ),
        _PROBE_NAME: encode_pilot_harness_cluster_probe_metadata(metadata),
        _STDOUT_NAME: capture.cluster_probe.stdout,
        _STDERR_NAME: capture.cluster_probe.stderr,
        _RESULT_NAME: encode_pilot_harness_preflight_result(capture.result),
    }


def _validate_capture(capture: PilotHarnessLinuxPreflightCapture) -> None:
    if not isinstance(capture, PilotHarnessLinuxPreflightCapture):
        raise TypeError("capture must be a PilotHarnessLinuxPreflightCapture")
    plan_sha256 = pilot_harness_deployment_plan_sha256(capture.plan)
    source = capture.deployment_plan_file
    if not (
        source.kind is PilotHarnessPathKind.REGULAR
        and source.owner_uid == 0
        and source.mode == 0o400
        and source.sha256 == plan_sha256
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "source deployment plan observation is untrusted"
        )
    if capture.observation.deployment_plan_sha256 != plan_sha256:
        raise PilotHarnessPreflightEvidenceStoreError(
            "observation does not bind the deployment plan"
        )
    if evaluate_pilot_harness_preflight(capture.plan, capture.observation) != capture.result:
        raise PilotHarnessPreflightEvidenceStoreError(
            "recorded preflight result does not match reevaluation"
        )
    metadata = build_pilot_harness_cluster_probe_metadata(capture.cluster_probe)
    scontrol = next(
        binding
        for binding in capture.plan.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    )
    if (
        metadata.argv != (str(scontrol.path), "show", "config")
        or metadata.timeout_seconds != _CLUSTER_PROBE_TIMEOUT_SECONDS
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "probe command does not match the frozen boundary"
        )
    if metadata.status is not capture.observation.cluster_probe_status:
        raise PilotHarnessPreflightEvidenceStoreError(
            "probe status does not match observation"
        )
    if metadata.status is PilotHarnessClusterProbeStatus.SUCCEEDED:
        if _cluster_name(capture.cluster_probe.stdout) != capture.observation.cluster_name:
            raise PilotHarnessPreflightEvidenceStoreError(
                "probe output does not match observed cluster"
            )


def materialize_pilot_harness_preflight_evidence(
    capture: PilotHarnessLinuxPreflightCapture,
) -> PilotHarnessPreflightEvidenceFiles:
    _validate_capture(capture)
    root = capture.plan.evidence_root
    parent = root.parent
    _safe_directory(parent)
    if _exists(root):
        raise PilotHarnessPreflightEvidenceAlreadyExistsError(
            f"evidence root already exists: {root}"
        )
    try:
        root.mkdir(mode=0o700)
        os.chmod(root, 0o700)
        preflight = root / _PREFLIGHT_DIRECTORY
        preflight.mkdir(mode=0o700)
        os.chmod(preflight, 0o700)
        _sync_directory(parent)
        _sync_directory(root)
    except OSError as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            f"cannot create preflight evidence directories: {root}"
        ) from exc
    files = _files(root)
    payloads = _payloads(capture)
    for name in _DATA_NAMES:
        _publish(files.preflight / name, payloads[name])
    manifest = _manifest(
        pilot_harness_deployment_plan_sha256(capture.plan),
        capture.result.disposition.value,
        payloads,
    )
    _publish(files.manifest, manifest)
    return files


def verify_pilot_harness_preflight_evidence(
    evidence_root: Path,
    expected_deployment_plan_sha256: str,
) -> VerifiedPilotHarnessPreflightEvidence:
    if not isinstance(evidence_root, Path) or not evidence_root.is_absolute():
        raise PilotHarnessPreflightEvidenceStoreError("evidence root must be absolute")
    if (
        not isinstance(expected_deployment_plan_sha256, str)
        or not _SHA256_RE.fullmatch(expected_deployment_plan_sha256)
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "expected deployment plan digest is invalid"
        )
    files = _files(evidence_root)
    _safe_directory(files.root)
    _safe_directory(files.preflight)
    if not _exists(files.manifest):
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight manifest is missing"
        )
    entries = {path.name for path in files.preflight.iterdir()}
    if entries != set(_ALL_NAMES):
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight directory contains missing or unknown entries"
        )
    payloads = {
        _PLAN_NAME: _read(files.deployment_plan, _MAX_JSON_BYTES),
        _OBSERVATION_NAME: _read(files.observation, _MAX_JSON_BYTES),
        _PROBE_NAME: _read(files.probe_metadata, _MAX_JSON_BYTES),
        _STDOUT_NAME: _read(files.probe_stdout, _MAX_RAW_BYTES, allow_empty=True),
        _STDERR_NAME: _read(files.probe_stderr, _MAX_RAW_BYTES, allow_empty=True),
        _RESULT_NAME: _read(files.result, _MAX_JSON_BYTES),
    }
    manifest = _read(files.manifest, _MAX_JSON_BYTES)
    try:
        plan = decode_pilot_harness_deployment_plan(payloads[_PLAN_NAME])
        observation = decode_pilot_harness_preflight_observation(
            payloads[_OBSERVATION_NAME]
        )
        metadata = decode_pilot_harness_cluster_probe_metadata(payloads[_PROBE_NAME])
        result = decode_pilot_harness_preflight_result(payloads[_RESULT_NAME])
    except (
        PilotHarnessDeploymentPlanDecodeError,
        PilotHarnessPreflightEvidenceDecodeError,
    ) as exc:
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight evidence contains an invalid canonical record"
        ) from exc
    plan_sha256 = pilot_harness_deployment_plan_sha256(plan)
    if (
        plan_sha256 != expected_deployment_plan_sha256
        or observation.deployment_plan_sha256 != plan_sha256
        or evidence_root != plan.evidence_root
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight evidence does not bind the expected deployment plan"
        )
    if manifest != _manifest(plan_sha256, result.disposition.value, payloads):
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight manifest is not canonical or does not match files"
        )
    stdout = payloads[_STDOUT_NAME]
    stderr = payloads[_STDERR_NAME]
    if (
        len(stdout) != metadata.stdout_size_bytes
        or hashlib.sha256(stdout).hexdigest() != metadata.stdout_sha256
        or len(stderr) != metadata.stderr_size_bytes
        or hashlib.sha256(stderr).hexdigest() != metadata.stderr_sha256
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "cluster probe raw bytes do not match metadata"
        )
    cluster_probe = PilotHarnessClusterProbeCapture(
        status=metadata.status,
        argv=metadata.argv,
        timeout_seconds=metadata.timeout_seconds,
        exit_code=metadata.exit_code,
        stdout=stdout,
        stderr=stderr,
    )
    scontrol = next(
        binding
        for binding in plan.artifacts
        if binding.role is PilotHarnessArtifactRole.SCONTROL
    )
    if (
        metadata.argv != (str(scontrol.path), "show", "config")
        or metadata.timeout_seconds != _CLUSTER_PROBE_TIMEOUT_SECONDS
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "cluster probe command does not match deployment plan"
        )
    if metadata.status is not observation.cluster_probe_status:
        raise PilotHarnessPreflightEvidenceStoreError(
            "cluster probe status does not match observation"
        )
    if metadata.status is PilotHarnessClusterProbeStatus.SUCCEEDED and (
        _cluster_name(stdout) != observation.cluster_name
    ):
        raise PilotHarnessPreflightEvidenceStoreError(
            "cluster probe output does not match observation"
        )
    if evaluate_pilot_harness_preflight(plan, observation) != result:
        raise PilotHarnessPreflightEvidenceStoreError(
            "preflight result does not match independent reevaluation"
        )
    return VerifiedPilotHarnessPreflightEvidence(
        plan=plan,
        observation=observation,
        probe_metadata=metadata,
        cluster_probe=cluster_probe,
        result=result,
    )
