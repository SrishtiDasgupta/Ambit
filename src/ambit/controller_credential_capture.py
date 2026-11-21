"""Enrollment-bound, privacy-safe controller environment presence snapshots.

This adapter observes one live process once. It does not establish credential
use, authorization, continuous coverage, or coverage of descendants.
"""

from __future__ import annotations

import errno as error_numbers

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .controller_capture import ControllerCaptureStore, ControllerProcessObservation, _canonical, _credentials, _subject
from .controller_capture_linux import observe_controller_process
from .controller_process_capture import _manifest
from .controller_process_projection import _digest
from .credential_context_capture_run import materialize_credential_context_capture, verify_credential_context_capture
from .host_clock import HostClockSource, read_host_clock_ns
from .schemas.credential_context import (
    CredentialCarrierKind, CredentialSubjectIdentity, CredentialVisibility, derive_process_lifetime_identity,
)
from .storage.json_credential_context_configuration import (
    decode_credential_classification_manifest, encode_credential_classification_manifest,
)


_BINDING = "ambit.controller-credential-capture-input/v0.1"
_SAMPLING = "ambit.controller-credential-sampling/v0.1"
_SUMMARY = "ambit.controller-credential-capture/v0.1"
_FILES = {"source-binding.json", "enrollment.json", "classification.json", "sampling.json", "native", "summary.json"}


class ControllerCredentialBackend:
    """Linux observations and explicit BOOTTIME; injectable for portable tests."""

    proc_root = Path("/proc")

    def observe(self, pid: int) -> ControllerProcessObservation:
        return observe_controller_process(pid=pid)

    def now(self) -> int:
        return read_host_clock_ns(HostClockSource.BOOTTIME)

    def utc_now(self) -> datetime:
        return datetime.now(timezone.utc)


def _credential_subject(observed: ControllerProcessObservation) -> CredentialSubjectIdentity:
    return CredentialSubjectIdentity(boot_id=observed.boot_id, tgid=observed.pid,
        process_start_ticks=observed.process_start_ticks, cgroup_id=observed.cgroup_id,
        process_lifetime_identity=derive_process_lifetime_identity(boot_id=observed.boot_id,
            tgid=observed.pid, process_start_ticks=observed.process_start_ticks))


def _json(store: ControllerCaptureStore, path: Path) -> dict[str, object]:
    payload = store._read(path)
    result = json.loads(payload)
    if not isinstance(result, dict) or _canonical(result) != payload:
        raise ValueError("controller credential metadata is not canonical")
    return result


def _sources(store: ControllerCaptureStore, run_id: str, classification_sha256: str,
             runtime_sha256: str, snapshot_sequence: int) -> tuple[dict[str, object], bytes]:
    _digest(classification_sha256)
    _digest(runtime_sha256)
    _digest(store.runtime_sha256)
    if type(snapshot_sequence) is not int or snapshot_sequence < 1:
        raise ValueError("controller credential snapshot sequence is invalid")
    session, _records = store._load(run_id)
    enrollment = _canonical(session.enrollment)
    return {"schema_version": _BINDING, "run_id": run_id,
            "plan_sha256": session.enrollment["plan_sha256"],
            "enrollment_sha256": hashlib.sha256(enrollment).hexdigest(),
            "classification_sha256": classification_sha256,
            "enrollment_runtime_sha256": store.runtime_sha256,
            "snapshot_runtime_sha256": runtime_sha256,
            "snapshot_sequence": snapshot_sequence}, enrollment


def _check_subjects(enrolled: ControllerProcessObservation, before: ControllerProcessObservation,
                    after: ControllerProcessObservation) -> None:
    if (before.identity_key != enrolled.identity_key or after.identity_key != before.identity_key
            or before.executable_sha256 != after.executable_sha256
            or _credentials(before.proc_status, "Gid") != _credentials(after.proc_status, "Gid")):
        raise ValueError("controller credential sampled subject disagrees or changed")


def _derive(store: ControllerCaptureStore, directory: Path, runtime_sha256: str) -> dict[str, object]:
    binding = _json(store, directory / "source-binding.json")
    if (set(binding) != {"schema_version", "run_id", "plan_sha256", "enrollment_sha256",
                         "classification_sha256", "enrollment_runtime_sha256", "snapshot_runtime_sha256", "snapshot_sequence"}
            or binding["schema_version"] != _BINDING):
        raise ValueError("controller credential input schema is unsupported")
    expected, enrollment = _sources(store, binding["run_id"], binding["classification_sha256"],
                                     runtime_sha256, binding["snapshot_sequence"])
    if binding != expected or store._read(directory / "enrollment.json") != enrollment:
        raise ValueError("controller credential enrollment or runtime binding disagrees")
    enrolled = json.loads(enrollment)
    proof = _json(store, directory / "sampling.json")
    if (set(proof) != {"schema_version", "clock_source", "clock_domain_id", "started_ns", "finished_ns", "before", "after"}
            or proof["schema_version"] != _SAMPLING or proof["clock_source"] != "CLOCK_BOOTTIME"
            or not isinstance(proof["before"], dict) or not isinstance(proof["after"], dict)):
        raise ValueError("controller credential sampling proof is invalid")
    before, after = _subject(proof["before"]), _subject(proof["after"])
    _check_subjects(_subject(enrolled["subject"]), before, after)
    start, finish = proof["started_ns"], proof["finished_ns"]
    if (type(start) is not int or type(finish) is not int
            or not enrolled["observed_monotonic_ns"] <= start <= finish
            or proof["clock_domain_id"] != "linux-boottime:" + before.boot_id):
        raise ValueError("controller credential sampling interval disagrees")
    policy_payload = store._read(directory / "classification.json")
    policy = decode_credential_classification_manifest(policy_payload)
    if (encode_credential_classification_manifest(policy) != policy_payload
            or hashlib.sha256(policy_payload).hexdigest() != binding["classification_sha256"]):
        raise ValueError("controller credential classification binding disagrees")
    native = verify_credential_context_capture(directory / "native")
    snapshot = native.snapshot
    plan = store.registry.load(binding["run_id"])
    if (native.subject != _credential_subject(before) or native.classification_manifest != policy
            or snapshot.run_id != plan.run_id or snapshot.cluster_name != plan.cluster_name
            or snapshot.node_name != before.source_host or snapshot.target_cgroup_id != before.cgroup_id
            or snapshot.snapshot_sequence != binding["snapshot_sequence"]
            or not plan.created_at_utc <= snapshot.captured_at_utc <= plan.expires_at_utc):
        raise ValueError("controller credential native snapshot binding disagrees")
    rules = {rule.carrier_label: rule for rule in policy.rules}
    labels = []
    for annotation in snapshot.annotations:
        rule = rules.get(annotation.carrier_label)
        if (rule is None or annotation.credential_class != rule.credential_class
                or annotation.exposure != rule.exposure or annotation.source_record_id is not None
                or annotation.carrier_kind != CredentialCarrierKind.ENVIRONMENT_VARIABLE
                or annotation.visibility != CredentialVisibility.PROCESS_ENVIRONMENT):
            raise ValueError("controller credential annotation policy disagrees")
        if not start <= annotation.observed_at_monotonic_ns <= finish:
            raise ValueError("controller credential annotation is outside the sampling interval")
        labels.append(annotation.carrier_label)
    # Presence is observed, not independently recoverable after secrets are discarded.
    # Retained annotations must nevertheless be a unique ordered subset of policy.
    if labels != [rule.carrier_label for rule in policy.rules if rule.carrier_label in labels]:
        raise ValueError("controller credential annotation order or multiplicity disagrees")
    return {"schema_version": _SUMMARY, "run_id": plan.run_id, "task_id": plan.task_id,
            "source_host": before.source_host, "clock_domain_id": proof["clock_domain_id"],
            "controller_process_identity": before.process_identity,
            "snapshot_sequence": snapshot.snapshot_sequence, "annotation_count": len(snapshot.annotations),
            "started_boottime_ns": start, "finished_boottime_ns": finish,
            "classification_sha256": binding["classification_sha256"],
            "status": "controller-credential-snapshot-bound", "verification": "pass",
            "coverage": "declared-environment-presence-single-process-snapshot",
            "values_recorded": False, "continuous_coverage": False, "descendant_coverage": False,
            "credential_use": "not-established", "authorization": "not-established",
            "execution_success": "not-established", "workflow_state": "proposals-only",
            "platform_qualified": False, "full_workflow_qualified": False}


def capture_controller_credentials(*, store: ControllerCaptureStore, run_id: str, classification: Path,
                                   classification_sha256: str, destination: Path, runtime_sha256: str,
                                   snapshot_sequence: int = 1,
                                   backend: ControllerCredentialBackend | None = None) -> dict[str, object]:
    """Sample an enrolled live controller; publish the outer marker only after replay.

    The caller is trusted administration, never the measured controller. Separate
    enrollment and sampling producer pins permit an explicitly selected producer.
    """
    binding, enrollment = _sources(store, run_id, classification_sha256, runtime_sha256, snapshot_sequence)
    policy_payload = store._read(classification)
    policy = decode_credential_classification_manifest(policy_payload)
    if (encode_credential_classification_manifest(policy) != policy_payload
            or hashlib.sha256(policy_payload).hexdigest() != classification_sha256):
        raise ValueError("controller credential classification source disagrees")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    store._directory(destination.parent)
    backend = ControllerCredentialBackend() if backend is None else backend
    enrolled = _subject(json.loads(enrollment)["subject"])
    destination.mkdir(mode=0o700)
    phase = 'prepare'
    try:
        store._write(destination / "source-binding.json", _canonical(binding))
        store._write(destination / "enrollment.json", enrollment)
        store._write(destination / "classification.json", policy_payload)
        started = backend.now()
        phase = 'observe-before'
        before = backend.observe(enrolled.pid)
        phase = 'validate-before'
        _check_subjects(enrolled, before, before)
        plan = store.registry.load(run_id)
        phase = 'native-capture'
        materialize_credential_context_capture(run_id=run_id, cluster_name=plan.cluster_name,
            node_name=before.source_host, snapshot_sequence=snapshot_sequence, subject=_credential_subject(before),
            classification_manifest_path=destination / "classification.json", destination=destination / "native",
            proc_root=backend.proc_root, monotonic_ns=backend.now, utc_clock=backend.utc_now)
        phase = 'observe-after'
        after = backend.observe(enrolled.pid)
        finished = backend.now()
        phase = 'publish-sampling'
        store._write(destination / "sampling.json", _canonical({"schema_version": _SAMPLING,
            "clock_source": "CLOCK_BOOTTIME", "clock_domain_id": "linux-boottime:" + before.boot_id,
            "started_ns": started, "finished_ns": finished, "before": before.document(), "after": after.document()}))
        # Bind the entire native tree across semantic replay, including its own manifest.
        original = _manifest(destination, store.trusted_uid)
        phase = 'replay'
        report = _derive(store, destination, runtime_sha256)
        if original != _manifest(destination, store.trusted_uid):
            raise ValueError("controller credential capture changed during replay")
        phase = 'publish-summary'
        store._write(destination / "summary.json", _canonical(report))
        marker = _manifest(destination, store.trusted_uid)
        store._sync_directories(destination / "native", destination)
        store._write(destination / "SHA256SUMS", marker)
        store._sync_directories(destination, destination.parent)
    except Exception as exc:
        # Do not retain exception text that could contain sensitive procfs contents.
        if not (destination / "SHA256SUMS").exists():
            errno = getattr(exc, 'errno', None)
            failure = {
                'failure_code': 'credential-snapshot-incomplete', 'sampling_phase': phase,
                'error_type': type(exc).__name__[:80], 'errno': errno if type(errno) is int else None}
            # A missing classification file or failed write is not evidence
            # about process lifetime. Record only a closed cause for the enrolled
            # subject's procfs paths. Never keep the exception text or filename.
            if phase in {'observe-before', 'native-capture', 'observe-after'}:
                subject_root = backend.proc_root / str(enrolled.pid)
                cause = exc
                for _ in range(8):
                    if (isinstance(cause, (FileNotFoundError, ProcessLookupError))
                            and cause.errno in {error_numbers.ENOENT, error_numbers.ESRCH}
                            and cause.filename in {str(subject_root / name) for name in
                                                    ('stat', 'status', 'cgroup', 'exe', 'environ')}):
                        failure['procfs_subject_unavailable'] = True
                        break
                    cause = cause.__cause__
                    if cause is None:
                        break
            store._write(destination / 'failure.json', _canonical(failure))
            store._sync_directories(destination, destination.parent)
        raise
    return {**report, "manifest_sha256": hashlib.sha256(marker).hexdigest()}


def verify_controller_credentials(*, store: ControllerCaptureStore, directory: Path,
                                  expected_manifest_sha256: str, runtime_sha256: str) -> dict[str, object]:
    """Replay retained bindings and policy semantics without consulting live procfs."""
    _digest(expected_manifest_sha256)
    store._directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES | {"SHA256SUMS"}:
        raise ValueError("controller credential boundary is incomplete")
    marker = store._read(directory / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller credential manifest disagrees")
    report = _derive(store, directory, runtime_sha256)
    if store._read(directory / "summary.json") != _canonical(report):
        raise ValueError("controller credential summary replay disagrees")
    if marker != _manifest(directory, store.trusted_uid):
        raise ValueError("controller credential boundary changed during replay")
    return {**report, "manifest_sha256": expected_manifest_sha256}
