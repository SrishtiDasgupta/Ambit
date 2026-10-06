"""Manifest-last evidence for one qualified pilot collector terminal stream."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import uuid
from dataclasses import dataclass
from pathlib import Path

from ..pilot_harness_collector_activation import PilotHarnessCollectorActiveCapture
from ..pilot_harness_collector_terminal import (
    PilotHarnessCollectorTerminalDisposition,
    PilotHarnessCollectorTerminalResult,
    evaluate_pilot_harness_collector_terminal,
)
from ..pilot_harness_collector_terminal_linux import (
    PilotHarnessLinuxCollectorTerminalCapture,
)
from ..pilot_harness_deployment_plan import (
    PilotHarnessDeploymentPlan,
    pilot_harness_deployment_plan_sha256,
)
from ..schemas.pilot_harness import PilotHarnessTransition
from .json_pilot_harness import (
    decode_pilot_harness_transition,
    encode_pilot_harness_transition,
)
from .jsonl_process_sensor_records import (
    ProcessSensorRecord,
    decode_process_sensor_record_line,
    encode_process_sensor_record,
)


SCHEMA_V01 = "ambit.pilot-harness-collector-terminal-manifest/v0.1"
_DIRECTORY = "collector-terminal"
_STREAM = "process.jsonl"
_STDERR = "collector.stderr"
_FINISHED = "workload-finished-transition.json"
_RESULT = "terminal-result.json"
_MANIFEST = "manifest.json"
_EVIDENCE = (_STREAM, _STDERR, _FINISHED, _RESULT)
_MAX_STREAM = 268_435_456
_MAX_OTHER = 16_777_216


class PilotHarnessCollectorTerminalEvidenceStoreError(RuntimeError):
    """Raised when terminal collector evidence is unsafe or inconsistent."""


@dataclass(frozen=True)
class VerifiedPilotHarnessCollectorTerminalEvidence:
    stream_bytes: bytes
    stderr_bytes: bytes
    result: PilotHarnessCollectorTerminalResult
    manifest_sha256: str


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
    ).encode()


def _sync(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _publish(path: Path, payload: bytes) -> None:
    partial = path.parent / f".{path.name}.{uuid.uuid4().hex}.partial"
    descriptor = os.open(
        partial,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o400,
    )
    try:
        os.fchmod(descriptor, 0o400)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(partial, path)
        partial.unlink()
        _sync(path.parent)
    except BaseException as exc:
        partial.unlink(missing_ok=True)
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            f"cannot publish terminal evidence: {path}"
        ) from exc


def _read(path: Path, *, allow_empty: bool = False) -> bytes:
    try:
        before = path.lstat()
    except OSError as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            f"terminal evidence is missing: {path}"
        ) from exc
    maximum = _MAX_STREAM if path.name == _STREAM else _MAX_OTHER
    if (
        stat.S_ISLNK(before.st_mode)
        or not stat.S_ISREG(before.st_mode)
        or stat.S_IMODE(before.st_mode) != 0o400
        or before.st_uid != os.geteuid()
        or before.st_size > maximum
        or (before.st_size == 0 and not allow_empty)
    ):
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            f"terminal evidence is unsafe: {path}"
        )
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as handle:
        payload = handle.read(maximum + 1)
        after = os.fstat(handle.fileno())
    if (
        (before.st_dev, before.st_ino, before.st_size)
        != (after.st_dev, after.st_ino, after.st_size)
        or len(payload) != before.st_size
    ):
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            f"terminal evidence changed while reading: {path}"
        )
    return payload


def _records(payload: bytes) -> tuple[ProcessSensorRecord, ...]:
    try:
        return tuple(
            decode_process_sensor_record_line(line)
            for line in payload.splitlines()
            if line
        )
    except ValueError as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal process stream is not decodable"
        ) from exc


def _result_data(
    result: PilotHarnessCollectorTerminalResult,
    collector_returncode: int,
) -> dict[str, object]:
    terminal = result.terminal_health
    return {
        "collector_returncode": collector_returncode,
        "disposition": result.disposition.value,
        "event_count": result.event_count,
        "failures": [item.value for item in result.failures],
        "process_stream_sha256": result.process_stream_sha256,
        "process_stream_size_bytes": result.process_stream_size_bytes,
        "terminal_health_sha256": None
        if terminal is None
        else hashlib.sha256(encode_process_sensor_record(terminal)).hexdigest(),
    }


def materialize_pilot_harness_collector_terminal_evidence(
    plan: PilotHarnessDeploymentPlan,
    active: PilotHarnessCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
    capture: PilotHarnessLinuxCollectorTerminalCapture,
) -> str:
    observed = evaluate_pilot_harness_collector_terminal(
        plan,
        active,
        workload_finished,
        capture.records,
        capture.stream_bytes,
        collector_returncode=capture.collector_returncode,
    )
    if observed != capture.result:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal capture is internally inconsistent"
        )
    directory = plan.evidence_root / _DIRECTORY
    try:
        directory.mkdir(mode=0o700)
        os.chmod(directory, 0o700)
    except OSError as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal evidence directory already exists or is unsafe"
        ) from exc
    payloads = {
        _STREAM: capture.stream_bytes,
        _STDERR: capture.stderr_bytes,
        _FINISHED: encode_pilot_harness_transition(workload_finished),
        _RESULT: _canonical(_result_data(observed, capture.collector_returncode)),
    }
    for name in _EVIDENCE:
        _publish(directory / name, payloads[name])
    manifest = _canonical(
        {
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                    "size_bytes": len(payloads[name]),
                }
                for name in _EVIDENCE
            ],
            "plan_sha256": pilot_harness_deployment_plan_sha256(plan),
            "run_id": plan.run_id,
            "schema_version": SCHEMA_V01,
        }
    )
    _publish(directory / _MANIFEST, manifest)
    return hashlib.sha256(manifest).hexdigest()


def verify_pilot_harness_collector_terminal_evidence(
    plan: PilotHarnessDeploymentPlan,
    active: PilotHarnessCollectorActiveCapture,
    workload_finished: PilotHarnessTransition,
) -> VerifiedPilotHarnessCollectorTerminalEvidence:
    directory = plan.evidence_root / _DIRECTORY
    try:
        metadata = directory.lstat()
        names = {path.name for path in directory.iterdir()}
    except OSError as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal evidence directory is missing"
        ) from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or stat.S_IMODE(metadata.st_mode) != 0o700
        or metadata.st_uid != os.geteuid()
        or names != {*_EVIDENCE, _MANIFEST}
    ):
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal evidence topology is unsafe or inexact"
        )
    payloads = {
        name: _read(directory / name, allow_empty=name == _STDERR)
        for name in (*_EVIDENCE, _MANIFEST)
    }
    try:
        manifest = json.loads(payloads[_MANIFEST])
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal manifest is invalid"
        ) from exc
    expected = {
        "files": [
            {
                "name": name,
                "sha256": hashlib.sha256(payloads[name]).hexdigest(),
                "size_bytes": len(payloads[name]),
            }
            for name in _EVIDENCE
        ],
        "plan_sha256": pilot_harness_deployment_plan_sha256(plan),
        "run_id": plan.run_id,
        "schema_version": SCHEMA_V01,
    }
    if manifest != expected or _canonical(manifest) != payloads[_MANIFEST]:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal manifest does not match its evidence"
        )
    decoded_finished = decode_pilot_harness_transition(payloads[_FINISHED])
    if decoded_finished != workload_finished:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal evidence names a different workload transition"
        )
    try:
        declared_result = json.loads(payloads[_RESULT])
        returncode = declared_result["collector_returncode"]
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal result is invalid"
        ) from exc
    records = _records(payloads[_STREAM])
    result = evaluate_pilot_harness_collector_terminal(
        plan,
        active,
        workload_finished,
        records,
        payloads[_STREAM],
        collector_returncode=returncode,
    )
    if _canonical(_result_data(result, returncode)) != payloads[_RESULT]:
        raise PilotHarnessCollectorTerminalEvidenceStoreError(
            "terminal decision does not reproduce from sealed evidence"
        )
    return VerifiedPilotHarnessCollectorTerminalEvidence(
        payloads[_STREAM],
        payloads[_STDERR],
        result,
        hashlib.sha256(payloads[_MANIFEST]).hexdigest(),
    )
