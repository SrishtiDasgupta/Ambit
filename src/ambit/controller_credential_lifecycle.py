"""Trusted snapshots at authenticated proposal boundaries; never continuous coverage."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_credential_capture import ControllerCredentialBackend, capture_controller_credentials, verify_controller_credentials
from .controller_process_capture import _manifest
from .production_native_run_evidence import _file
from .storage.json_credential_context_configuration import decode_credential_classification_manifest


class ControllerCredentialLifecycleIncompleteError(ValueError):
    """Valid retained snapshots without a declared workflow terminal boundary."""

    def __init__(self, prefix: dict[str, object]) -> None:
        self.prefix = {
            "schema_version": "ambit.controller-credential-prefix/v0.1",
            "reason": "controller-terminal-proposal-missing",
            "coverage": "retained-authenticated-boundary-snapshots-only",
            "full_workflow_qualified": False,
            **prefix,
        }
        super().__init__("credential lifecycle incomplete: terminal snapshot unavailable")


def _source(store: ControllerCaptureStore, launch_plan: Path, launch_plan_sha256: str) -> tuple[dict[str, object], Path, bytes]:
    from .controller_capture_launcher_linux import decode_controller_launch_plan
    payload = store._read(launch_plan)
    plan = decode_controller_launch_plan(payload)
    if hashlib.sha256(payload).hexdigest() != launch_plan_sha256 or plan["schema_version"] != "ambit.controller-launch-plan/v0.6":
        raise ValueError("credential lifecycle requires the exact v0.6 launch plan")
    return plan, Path(plan["output_directory"]) / "credential-capture", payload


def initialize_controller_credentials(*, store: ControllerCaptureStore, launch_plan: Path,
                                      launch_plan_sha256: str) -> None:
    """Freeze the trusted classification before releasing any controller code."""
    plan, root, payload = _source(store, launch_plan, launch_plan_sha256)
    policy = store._read(Path(plan["credential_classification"]))
    decode_credential_classification_manifest(policy)
    if hashlib.sha256(policy).hexdigest() != plan["credential_classification_sha256"]:
        raise ValueError("credential lifecycle classification disagrees")
    store._directory(root.parent)
    root.mkdir(mode=0o700)
    store._write(root / "launch-plan.json", payload)
    store._write(root / "classification.json", policy)
    store._write(root / "lock", b"", mode=0o600)
    store._sync_directories(root, root.parent)


@contextmanager
def _locked(store: ControllerCaptureStore, root: Path) -> Iterator[None]:
    store._directory(root)
    descriptor = os.open(root / "lock", os.O_RDWR | os.O_NOFOLLOW)
    try:
        metadata = os.fstat(descriptor)
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != store.trusted_uid
                or stat.S_IMODE(metadata.st_mode) != 0o600 or metadata.st_nlink != 1 or metadata.st_size != 0):
            raise ValueError("credential lifecycle lock is unsafe")
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def require_controller_credentials_live(*, store: ControllerCaptureStore, launch_plan: Path,
                                        launch_plan_sha256: str) -> None:
    _plan, root, payload = _source(store, launch_plan, launch_plan_sha256)
    store._directory(root)
    if (root / "failure.json").exists():
        raise ValueError("controller credential capture failed; prefix retained")
    if store._read(root / "launch-plan.json") != payload:
        raise ValueError("controller credential launch source changed")


def _records(store: ControllerCaptureStore, plan: dict[str, object], digest: str) -> list[dict[str, object]]:
    session, records = store._load(plan["run_id"])
    if session.enrollment["launch_plan_sha256"] != digest:
        raise ValueError("credential lifecycle enrollment launch binding disagrees")
    return records


def _cell(store: ControllerCaptureStore, root: Path, record: dict[str, object], plan: dict[str, object]) -> dict[str, object]:
    directory = root / ("proposal-%06d" % record["sequence"])
    store._directory(directory)
    if {p.name for p in directory.iterdir()} != {"event.json", "snapshot", "receipt.json", "SHA256SUMS"}:
        raise ValueError("credential boundary inventory disagrees")
    marker = store._read(directory / "SHA256SUMS")
    if marker != _manifest(directory, store.trusted_uid):
        raise ValueError("credential boundary manifest disagrees")
    if store._read(directory / "event.json") != _canonical(record):
        raise ValueError("credential boundary request binding disagrees")
    receipt_payload = store._read(directory / "receipt.json")
    receipt = json.loads(receipt_payload)
    expected = verify_controller_credentials(store=store, directory=directory / "snapshot",
        expected_manifest_sha256=receipt["manifest_sha256"], runtime_sha256=store.runtime_sha256)
    if (_canonical(expected) != receipt_payload or expected["run_id"] != plan["run_id"]
            or expected["snapshot_sequence"] != record["sequence"]
            or expected["classification_sha256"] != plan["credential_classification_sha256"]
            or expected["started_boottime_ns"] < record["observed_monotonic_ns"]):
        raise ValueError("credential boundary snapshot binding disagrees")
    if marker != _manifest(directory, store.trusted_uid):
        raise ValueError("credential boundary changed during replay")
    return expected


def capture_controller_credential_boundary(*, store: ControllerCaptureStore, launch_plan: Path,
                                          launch_plan_sha256: str, request: dict[str, object],
                                          receipt: dict[str, object]) -> None:
    """Complete sampling before acknowledgement; failed prefixes cannot be retried away."""
    plan, root, _payload = _source(store, launch_plan, launch_plan_sha256)
    with _locked(store, root):
        require_controller_credentials_live(store=store, launch_plan=launch_plan, launch_plan_sha256=launch_plan_sha256)
        records = _records(store, plan, launch_plan_sha256)
        record = records[-1]
        if (record["request"] != request or record["sequence"] != receipt["sequence"]
                or hashlib.sha256(_canonical(record)).hexdigest() != receipt["record_sha256"]):
            raise ValueError("credential boundary journal receipt disagrees")
        directory = root / ("proposal-%06d" % record["sequence"])
        try:
            if directory.exists() or directory.is_symlink():
                _cell(store, root, record, plan)
                return
            if (root / "SHA256SUMS").exists():
                raise ValueError("credential lifecycle is already sealed")
            directory.mkdir(mode=0o700)
            store._write(directory / "event.json", _canonical(record))
            result = capture_controller_credentials(store=store, run_id=plan["run_id"],
                classification=root / "classification.json", classification_sha256=plan["credential_classification_sha256"],
                destination=directory / "snapshot", runtime_sha256=store.runtime_sha256,
                snapshot_sequence=record["sequence"], backend=ControllerCredentialBackend())
            store._write(directory / "receipt.json", _canonical(result))
            store._write(directory / "SHA256SUMS", _manifest(directory, store.trusted_uid))
            _cell(store, root, record, plan)
            store._sync_directories(directory, root)
        except Exception:
            if not (root / "failure.json").exists():
                store._write(root / "failure.json", _canonical({"failure_code": "credential-boundary-incomplete", "sequence": record["sequence"]}))
                store._sync_directories(root)
            raise


def _report(store: ControllerCaptureStore, plan: dict[str, object], root: Path, digest: str, finished: int) -> dict[str, object]:
    store._directory(root)
    records = _records(store, plan, digest)
    if (type(finished) is not int or not records or records[-1]["request"]["kind"] != "terminal"
            or {p.name for p in root.glob("proposal-*")} != {"proposal-%06d" % r["sequence"] for r in records}):
        raise ValueError("credential request boundary coverage is incomplete")
    store.verify(plan["run_id"])
    if store._read(root / "launch-plan.json") != _canonical(plan):
        raise ValueError("credential lifecycle launch binding disagrees")
    if hashlib.sha256(store._read(root / "classification.json")).hexdigest() != plan["credential_classification_sha256"]:
        raise ValueError("credential lifecycle policy binding disagrees")
    results = [_cell(store, root, record, plan) for record in records]
    for index, result in enumerate(results):
        end = records[index + 1]["observed_monotonic_ns"] if index + 1 < len(records) else finished
        if result["finished_boottime_ns"] > end:
            raise ValueError("credential snapshot crossed a subsequent boundary or process exit")
    task_exit = _task_exit(store, plan, root, finished)
    return {"schema_version": "ambit.controller-credential-lifecycle/v0.1", "run_id": plan["run_id"],
            "launch_plan_sha256": digest, "task_exit_sha256": hashlib.sha256(task_exit).hexdigest(),
            "journal_manifest_sha256": _file(store._root(plan["run_id"]) / "SHA256SUMS"),
            "controller_finished_boottime_ns": finished, "request_boundary_count": len(records),
            "annotation_count": sum(r["annotation_count"] for r in results),
            "coverage": "authenticated-proposal-boundary-snapshots", "continuous_coverage": False,
            "descendant_coverage": False, "execution_success": "separate-source-required",
            "workflow_state": "proposals-only", "full_workflow_qualified": False, "verification": "pass"}


def _task_exit(store: ControllerCaptureStore, plan: dict[str, object], root: Path, finished: int) -> bytes:
    task_exit = store._read(root.parent / "task-exit.json")
    exit_record = json.loads(task_exit)
    state, _ = store._load(plan["run_id"])
    actor = state.subject
    expected_exit = {"schema_version": "ambit.controller-observed-task-exit/v0.1", "run_id": plan["run_id"],
        "source_host": actor.source_host, "boot_id": actor.boot_id, "clock_domain_id": "linux-boottime:" + actor.boot_id,
        "controller_process_identity": actor.process_identity, "pid": actor.pid, "target_cgroup_id": actor.cgroup_id,
        "process_returncode": exit_record.get("process_returncode"), "controller_finished_boottime_ns": finished}
    if (type(finished) is not int or finished < state.enrollment["observed_monotonic_ns"]
            or type(expected_exit["process_returncode"]) is not int or task_exit != _canonical(expected_exit)):
        raise ValueError("credential lifecycle task exit disagrees")
    return task_exit


def _exit_prefix(store: ControllerCaptureStore, plan: dict[str, object], root: Path,
                 digest: str, finished: int) -> dict[str, object]:
    """Bind valid earlier samples and a missing final sample to the trusted exit."""
    evidence = _manifest(root, store.trusted_uid)
    journal_path = store._root(plan["run_id"]) / "phase-journal.jsonl"
    journal_pin = _file(journal_path)
    records = _records(store, plan, digest)
    exit_payload = _task_exit(store, plan, root, finished)
    expected = {"launch-plan.json", "classification.json", "lock"}
    expected.update("proposal-%06d" % record["sequence"] for record in records)
    terminal_received = bool(records and records[-1]["request"]["kind"] == "terminal")
    reason = "controller-terminal-proposal-missing"
    unavailable = None
    has_failure = (root / "failure.json").exists()
    if has_failure:
        if not records:
            raise ValueError("controller credential capture failed without a recorded proposal")
        last = records[-1]
        directory = root / ("proposal-%06d" % last["sequence"])
        failure = json.loads(store._read(directory / "snapshot/failure.json"))
        marker = {"failure_code": "credential-boundary-incomplete", "sequence": last["sequence"]}
        if (store._read(root / "failure.json") != _canonical(marker)
                or store._read(directory / "event.json") != _canonical(last)
                or {p.name for p in directory.iterdir()} != {"event.json", "snapshot"}
                or failure.get("failure_code") != "credential-snapshot-incomplete"
                or failure.get("sampling_phase") not in {"observe-before", "native-capture", "observe-after"}
                or failure.get("procfs_subject_unavailable") is not True
                or (directory / "snapshot/SHA256SUMS").exists()):
            raise ValueError("controller credential capture failed outside the exit boundary")
        reason = "controller-process-unavailable-during-final-snapshot"
        unavailable = last["sequence"]
        expected.add("failure.json")
    elif terminal_received:
        raise ValueError("credential exit prefix cannot replace a complete terminal proposal")
    if ({p.name for p in root.iterdir()} != expected
            or hashlib.sha256(store._read(root / "launch-plan.json")).hexdigest() != digest
            or hashlib.sha256(store._read(root / "classification.json")).hexdigest() != plan["credential_classification_sha256"]):
        raise ValueError("credential exit prefix source or inventory disagrees")

    retained = records[:-1] if unavailable is not None else records
    results = [_cell(store, root, record, plan) for record in retained]
    for index, result in enumerate(results):
        end = min(finished, records[index + 1]["observed_monotonic_ns"]) if index + 1 < len(records) else finished
        if result["finished_boottime_ns"] > end:
            raise ValueError("retained credential snapshot crosses a subsequent boundary or exit")
    if (evidence != _manifest(root, store.trusted_uid) or journal_pin != _file(journal_path)
            or exit_payload != _task_exit(store, plan, root, finished)):
        raise ValueError("credential exit prefix changed during replay")
    return {"schema_version": "ambit.controller-credential-prefix/v0.2",
            "reason": reason, "run_id": plan["run_id"], "launch_plan_sha256": digest,
            "task_exit_sha256": hashlib.sha256(exit_payload).hexdigest(),
            "controller_finished_boottime_ns": finished, "phase_journal_sha256": journal_pin,
            "credential_source_manifest_sha256": hashlib.sha256(evidence).hexdigest(),
            "terminal_proposal_received": terminal_received, "terminal_snapshot": "unavailable",
            "unavailable_snapshot_sequence": unavailable, "snapshot_count": len(results),
            "annotation_count": sum(r["annotation_count"] for r in results),
            "coverage": "retained-authenticated-boundary-snapshots-only",
            "complete": False, "continuous_coverage": False, "full_workflow_qualified": False}


def finalize_controller_credentials(*, store: ControllerCaptureStore, launch_plan: Path,
                                   launch_plan_sha256: str, controller_finished_boottime_ns: int) -> dict[str, object]:
    plan, root, _payload = _source(store, launch_plan, launch_plan_sha256)
    with _locked(store, root):
        records = _records(store, plan, launch_plan_sha256)
        if ((root / "failure.json").exists() or not records
                or records[-1]["request"]["kind"] != "terminal"):
            raise ControllerCredentialLifecycleIncompleteError(
                _exit_prefix(store, plan, root, launch_plan_sha256, controller_finished_boottime_ns)
            )
        require_controller_credentials_live(store=store, launch_plan=launch_plan, launch_plan_sha256=launch_plan_sha256)
        if {p.name for p in root.iterdir() if not p.name.startswith("proposal-")} != {"launch-plan.json", "classification.json", "lock"}:
            raise ValueError("credential lifecycle is not an unpublished capture")
        before = _manifest(root, store.trusted_uid)
        report = _report(store, plan, root, launch_plan_sha256, controller_finished_boottime_ns)
        if before != _manifest(root, store.trusted_uid):
            raise ValueError("credential lifecycle changed during replay")
        store._write(root / "summary.json", _canonical(report))
        marker = _manifest(root, store.trusted_uid)
        store._write(root / "SHA256SUMS", marker)
        store._sync_directories(root, root.parent)
        return {**report, "manifest_sha256": hashlib.sha256(marker).hexdigest()}


def verify_controller_credential_exit_prefix(*, store: ControllerCaptureStore, launch_plan: Path,
                                            launch_plan_sha256: str) -> dict[str, object]:
    """Replay the exit-bound diagnostic without promoting it to a complete capture."""
    plan, root, _payload = _source(store, launch_plan, launch_plan_sha256)
    with _locked(store, root):
        path = root.parent / "credential-prefix.json"
        payload = store._read(path)
        report = _exit_prefix(store, plan, root, launch_plan_sha256,
                              json.loads(payload)["controller_finished_boottime_ns"])
        if _canonical(report) != payload or store._read(path) != payload:
            raise ValueError("credential exit prefix replay disagrees")
        return report


def verify_controller_credential_lifecycle(*, store: ControllerCaptureStore, launch_plan: Path,
                                         launch_plan_sha256: str, expected_manifest_sha256: str) -> dict[str, object]:
    plan, root, _payload = _source(store, launch_plan, launch_plan_sha256)
    store._directory(root)
    if {p.name for p in root.iterdir() if not p.name.startswith("proposal-")} != {"launch-plan.json", "classification.json", "lock", "summary.json", "SHA256SUMS"}:
        raise ValueError("credential lifecycle inventory disagrees")
    marker = store._read(root / "SHA256SUMS")
    if hashlib.sha256(marker).hexdigest() != expected_manifest_sha256 or marker != _manifest(root, store.trusted_uid):
        raise ValueError("credential lifecycle manifest disagrees")
    payload = store._read(root / "summary.json")
    report = _report(store, plan, root, launch_plan_sha256, json.loads(payload)["controller_finished_boottime_ns"])
    if _canonical(report) != payload or marker != _manifest(root, store.trusted_uid):
        raise ValueError("credential lifecycle semantic replay disagrees")
    return {**report, "manifest_sha256": expected_manifest_sha256}


def verify_controller_credential_prefix(*, store: ControllerCaptureStore, launch_plan: Path,
                                       launch_plan_sha256: str) -> dict[str, object]:
    """Replay an interrupted, acknowledged prefix without promoting it to completeness."""
    plan, root, payload = _source(store, launch_plan, launch_plan_sha256)
    store._directory(root)
    records = _records(store, plan, launch_plan_sha256)
    expected = {"launch-plan.json", "classification.json", "lock"} | {"proposal-%06d" % r["sequence"] for r in records}
    if ({p.name for p in root.iterdir()} != expected or not records
            or store._read(root / "launch-plan.json") != payload
            or hashlib.sha256(store._read(root / "classification.json")).hexdigest() != plan["credential_classification_sha256"]):
        raise ValueError("interrupted credential prefix coverage disagrees")
    before = _manifest(root, store.trusted_uid)
    results = [_cell(store, root, record, plan) for record in records]
    if before != _manifest(root, store.trusted_uid):
        raise ValueError("interrupted credential prefix changed during replay")
    return {"snapshot_count": len(results), "annotation_count": sum(r["annotation_count"] for r in results),
            "complete": False, "continuous_coverage": False}
