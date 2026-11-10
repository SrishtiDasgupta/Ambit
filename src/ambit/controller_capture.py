"""Trusted controller enrollment and append-only host-local stage proposals.

This is control-plane capture, not an observation that a proposed phase occurred.
Only trusted setup may enroll a process; ordinary peers can submit proposals for
that exact enrolled lifetime. Kernel/process capture and corroboration are separate.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import stat
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .identifiers import RawEvidenceReference, canonical_record_id
from .production_native_run_registry import (
    ProductionNativeRunRegistry, encode_production_native_run_plan,
)
from .production_runtime_subject_linux import _process_start_ticks, _process_tgid, _cgroup_membership
from .schemas.canonical_records import CanonicalRecordEnvelope, RecordType
from .schemas.operation_records import InitiatorReference, InitiatorType
from .schemas.state_change_records import (
    STATE_CHANGE_SCHEMA_V02, StateChangeRecord, StateEvidenceKind,
    StateFamily, StateSubjectReference, StateSubjectType, WorkflowStageV02,
)


_ENROLLMENT = "ambit.controller-enrollment/v0.1"
_EVENT = "ambit.controller-phase-capture/v0.1"
_SUMMARY = "ambit.controller-capture-summary/v0.1"
_SUBJECT = "ambit.controller-process-observation/v0.1"
_MAX_JOURNAL = 64 * 1024 * 1024
_MAX_LINE = 64 * 1024
_TERMINAL = {WorkflowStageV02.TERMINAL_SUCCESS, WorkflowStageV02.TERMINAL_FAILURE}


def _boot_time_ns() -> int:
    if not hasattr(time, "CLOCK_BOOTTIME"):
        raise ValueError("controller host capture requires Linux CLOCK_BOOTTIME")
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _credentials(payload: bytes, key: str) -> int:
    prefix = key.encode("ascii") + b":"
    lines = [line.split(b":", 1)[1].split() for line in payload.splitlines() if line.startswith(prefix)]
    if len(lines) != 1 or len(lines[0]) != 4:
        raise ValueError("controller credential observation is incomplete")
    values = tuple(int(value) for value in lines[0])
    if min(values) < 0 or len(set(values)) != 1:
        raise ValueError("controller credential observation disagrees")
    return values[0]


@dataclass(frozen=True)
class ControllerProcessObservation:
    source_host: str
    boot_id: str
    proc_stat: bytes
    proc_status: bytes
    proc_cgroup: bytes
    cgroup_id: int
    executable_sha256: str

    def __post_init__(self) -> None:
        if (not isinstance(self.source_host, str) or not self.source_host.strip() or self.source_host.strip() != self.source_host
                or not isinstance(self.boot_id, str) or str(uuid.UUID(self.boot_id)) != self.boot_id
                or type(self.cgroup_id) is not int or self.cgroup_id < 1
                or not isinstance(self.executable_sha256, str)
                or re.fullmatch(r"[0-9a-f]{64}", self.executable_sha256) is None
                or any(not isinstance(value, bytes) or not value or len(value) > 16384
                       for value in (self.proc_stat, self.proc_status, self.proc_cgroup))):
            raise ValueError("controller process observation is invalid")
        if self.pid != _process_tgid(self.proc_status, self.pid):
            raise ValueError("controller must be an observed process leader")
        _process_start_ticks(self.proc_stat, self.pid)
        _cgroup_membership(self.proc_cgroup)
        _credentials(self.proc_status, "Uid")
        _credentials(self.proc_status, "Gid")

    @property
    def pid(self) -> int:
        return int(self.proc_stat.split(b"(", 1)[0].strip())

    @property
    def uid(self) -> int:
        return _credentials(self.proc_status, "Uid")

    @property
    def process_start_ticks(self) -> int:
        return _process_start_ticks(self.proc_stat, self.pid)

    @property
    def process_identity(self) -> str:
        return f"linux-process:{self.boot_id}:{self.pid}:start:{self.process_start_ticks}"

    @property
    def identity_key(self) -> tuple[object, ...]:
        return (self.source_host, self.boot_id, self.pid, self.process_start_ticks, self.uid,
                _cgroup_membership(self.proc_cgroup), self.cgroup_id)

    def document(self) -> dict[str, object]:
        return {"schema_version": _SUBJECT, "source_host": self.source_host, "boot_id": self.boot_id,
                "proc_stat_hex": self.proc_stat.hex(), "proc_status_hex": self.proc_status.hex(),
                "proc_cgroup_hex": self.proc_cgroup.hex(), "cgroup_id": self.cgroup_id,
                "executable_sha256": self.executable_sha256}


def _subject(value: dict[str, object]) -> ControllerProcessObservation:
    if set(value) != {"schema_version", "source_host", "boot_id", "proc_stat_hex", "proc_status_hex",
                      "proc_cgroup_hex", "cgroup_id", "executable_sha256"} or value["schema_version"] != _SUBJECT:
        raise ValueError("unsupported controller subject schema")
    return ControllerProcessObservation(
        source_host=value["source_host"], boot_id=value["boot_id"],
        proc_stat=bytes.fromhex(value["proc_stat_hex"]), proc_status=bytes.fromhex(value["proc_status_hex"]),
        proc_cgroup=bytes.fromhex(value["proc_cgroup_hex"]), cgroup_id=value["cgroup_id"],
        executable_sha256=value["executable_sha256"],
    )


def _request(value: dict[str, object]) -> None:
    if (not isinstance(value, dict) or set(value) != {"sequence", "stage", "kind", "payload_sha256"}
            or type(value["sequence"]) is not int or value["sequence"] < 1
            or value["kind"] not in {"begin-tool", "end-tool", "terminal"}
            or not isinstance(value["payload_sha256"], str)
            or re.fullmatch(r"[0-9a-f]{64}", value["payload_sha256"]) is None):
        raise ValueError("controller capture request is invalid")
    stage = WorkflowStageV02(value["stage"])
    if value["kind"] == "terminal" and stage not in _TERMINAL:
        raise ValueError("controller capture terminal proposal is invalid")


@dataclass
class _Session:
    enrollment: dict[str, object]
    subject: ControllerProcessObservation
    offset: int
    last_hash: str
    last_time: int
    count: int = 0
    last_record: dict[str, object] | None = None
    journal_identity: tuple[int, ...] | None = None


class ControllerCaptureStore:
    """One trusted host's process-bound control-plane source store.

    Production launchers use trusted_uid=0. The explicit alternate UID permits
    portable fixtures; it does not establish a root-authenticated platform claim.
    """

    def __init__(self, *, root: Path, registry: ProductionNativeRunRegistry,
                 trusted_uid: int = 0, monotonic_ns: Callable[[], int] = _boot_time_ns,
                 runtime_sha256: str | None = None,
                 wall_clock_utc: Callable[[], datetime] | None = None) -> None:
        if type(trusted_uid) is not int or trusted_uid < 0 or not callable(monotonic_ns):
            raise ValueError("controller capture configuration is invalid")
        self.root, self.registry, self.trusted_uid = root, registry, trusted_uid
        self._clock = monotonic_ns
        self._wall_clock = (lambda: datetime.now(timezone.utc)) if wall_clock_utc is None else wall_clock_utc
        if runtime_sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", runtime_sha256) is None:
            raise ValueError("controller capture implementation digest is invalid")
        self.runtime_sha256 = runtime_sha256
        self._sessions: dict[str, _Session] = {}
        self._lock = threading.RLock()
        self._directory(root)

    def _directory(self, path: Path) -> None:
        metadata = path.lstat()
        if (not path.is_absolute() or ".." in path.parts or not stat.S_ISDIR(metadata.st_mode)
                or stat.S_ISLNK(metadata.st_mode) or metadata.st_uid != self.trusted_uid
                or stat.S_IMODE(metadata.st_mode) != 0o700):
            raise ValueError("unsafe controller capture directory")

    def _root(self, run_id: str) -> Path:
        if not isinstance(run_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", run_id) is None:
            raise ValueError("controller capture run selector is invalid")
        return self.root / run_id

    def _read(self, path: Path, *, journal: bool = False) -> bytes:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            before = os.fstat(stream.fileno())
            modes = {0o400, 0o600} if journal else {0o400}
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != self.trusted_uid
                    or stat.S_IMODE(before.st_mode) not in modes
                    or before.st_size > (_MAX_JOURNAL if journal else 1024 * 1024)):
                raise ValueError("unsafe controller capture source")
            payload = stream.read()
            after = os.fstat(stream.fileno())
            if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                    after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError("controller capture source changed while read")
            return payload

    def _write(self, path: Path, payload: bytes, mode: int = 0o400) -> None:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())

    def enroll(self, *, run_id: str, subject: ControllerProcessObservation, requester_uid: int,
               launch_plan_sha256: str | None = None) -> dict[str, object]:
        with self._lock:
            if requester_uid != self.trusted_uid:
                raise ValueError("trusted enrollment is required")
            if launch_plan_sha256 is not None and re.fullmatch(r"[0-9a-f]{64}", launch_plan_sha256) is None:
                raise ValueError("controller launch-plan digest is invalid")
            plan = self.registry.load(run_id)
            now = self._wall_clock()
            if (not isinstance(now, datetime) or now.tzinfo is None
                    or not plan.created_at_utc <= now <= plan.expires_at_utc):
                raise ValueError("controller enrollment is outside the frozen registration window")
            if subject.uid != plan.execution_uid:
                raise ValueError("enrolled controller disagrees with frozen execution identity")
            root = self._root(run_id)
            root.mkdir(mode=0o700)
            plan_payload = encode_production_native_run_plan(plan)
            timestamp = self._clock()
            if type(timestamp) is not int or timestamp < 0:
                raise ValueError("controller capture clock is invalid")
            document = {"schema_version": _ENROLLMENT, "run_id": run_id, "task_id": plan.task_id,
                        "plan_sha256": _sha(plan_payload), "collector_uid": self.trusted_uid,
                        "observed_monotonic_ns": timestamp, "subject": subject.document(),
                        "observed_at_utc": now.astimezone(timezone.utc).isoformat(),
                        "collector_runtime_sha256": self.runtime_sha256, "launch_plan_sha256": launch_plan_sha256,
                        "clock_source": "CLOCK_BOOTTIME",
                        "identity_strength": "trusted-procfs-lifetime-snapshot",
                        "execution_success": "not-established", "process_trace": "separate-source-required"}
            self._write(root / "plan.json", plan_payload)
            self._write(root / "enrollment.json", _canonical(document))
            self._write(root / "phase-journal.jsonl", b"", 0o600)
            self._sessions[run_id] = _Session(document, subject, 0, _sha(_canonical(document)), timestamp)
            self._sessions[run_id].journal_identity = self._journal_identity((root / "phase-journal.jsonl").lstat())
            self._sync_directories(root, root.parent)
            return document

    def _load(self, run_id: str) -> tuple[_Session, list[dict[str, object]]]:
        root = self._root(run_id)
        self._directory(root)
        plan_payload = self._read(root / "plan.json")
        if plan_payload != encode_production_native_run_plan(self.registry.load(run_id)):
            raise ValueError("controller enrollment plan disagrees with trusted registry")
        payload = self._read(root / "enrollment.json")
        enrollment = json.loads(payload)
        subject = _subject(enrollment["subject"])
        plan = self.registry.load(run_id)
        observed = datetime.fromisoformat(enrollment["observed_at_utc"])
        expected = {"schema_version": _ENROLLMENT, "run_id": run_id, "task_id": plan.task_id,
                    "plan_sha256": _sha(plan_payload), "collector_uid": self.trusted_uid,
                    "observed_monotonic_ns": enrollment["observed_monotonic_ns"],
                    "observed_at_utc": enrollment["observed_at_utc"],
                    "collector_runtime_sha256": self.runtime_sha256,
                    "clock_source": "CLOCK_BOOTTIME",
                    "launch_plan_sha256": enrollment.get("launch_plan_sha256"),
                    "subject": subject.document(), "identity_strength": "trusted-procfs-lifetime-snapshot",
                    "execution_success": "not-established", "process_trace": "separate-source-required"}
        if (payload != _canonical(expected) or subject.uid != plan.execution_uid
                or observed.tzinfo is None or observed.utcoffset().total_seconds() != 0
                or not plan.created_at_utc <= observed <= plan.expires_at_utc
                or observed.isoformat() != enrollment["observed_at_utc"]
                or (enrollment.get("launch_plan_sha256") is not None
                    and (not isinstance(enrollment["launch_plan_sha256"], str)
                         or re.fullmatch(r"[0-9a-f]{64}", enrollment["launch_plan_sha256"]) is None))
                or type(enrollment["observed_monotonic_ns"]) is not int or enrollment["observed_monotonic_ns"] < 0):
            raise ValueError("controller enrollment is invalid")
        state = _Session(enrollment, subject, 0, _sha(payload), enrollment["observed_monotonic_ns"])
        records = []
        before = self._journal_identity((root / "phase-journal.jsonl").lstat())
        for line in self._read(root / "phase-journal.jsonl", journal=True).splitlines(keepends=True):
            if len(line) > _MAX_LINE or not line.endswith(b"\n"):
                raise ValueError("controller capture journal line is invalid")
            record = json.loads(line)
            _request(record["request"])
            current = _subject(record["subject"])
            expected_keys = {"schema_version", "run_id", "sequence", "evidence_kind", "clock_domain_id",
                             "observed_monotonic_ns", "previous_record_sha256", "request", "subject"}
            if (set(record) != expected_keys or _canonical(record) != line or record["schema_version"] != _EVENT
                    or record["run_id"] != run_id or record["evidence_kind"] != "proposed"
                    or record["clock_domain_id"] != f"linux-boottime:{subject.boot_id}"
                    or current.identity_key != subject.identity_key
                    or type(record["sequence"]) is not int or record["sequence"] != state.count + 1
                    or record["request"]["sequence"] != record["sequence"]
                    or type(record["observed_monotonic_ns"]) is not int
                    or record["observed_monotonic_ns"] <= state.last_time
                    or record["previous_record_sha256"] != state.last_hash
                    or (state.last_record is not None and state.last_record["request"]["kind"] == "terminal")):
                raise ValueError("controller capture journal chain disagrees")
            state.count += 1
            state.offset += len(line)
            state.last_hash, state.last_time, state.last_record = _sha(line), record["observed_monotonic_ns"], record
            records.append(record)
        state.journal_identity = self._journal_identity((root / "phase-journal.jsonl").lstat())
        if before != state.journal_identity:
            raise ValueError("controller journal changed during replay")
        return state, records

    @staticmethod
    def _journal_identity(metadata: os.stat_result) -> tuple[int, ...]:
        return (metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mode,
                metadata.st_uid, metadata.st_mtime_ns, metadata.st_ctime_ns)

    def _ack(self, state: _Session) -> dict[str, object]:
        return {"sequence": state.count, "record_sha256": state.last_hash,
                "request_sha256": _sha(_canonical(state.last_record["request"])),
                "observed_monotonic_ns": state.last_time, "evidence_kind": "proposed",
                "clock_domain_id": f"linux-boottime:{state.subject.boot_id}"}

    def record(self, *, run_id: str, request: dict[str, object], peer_pid: int,
               peer_uid: int, subject: ControllerProcessObservation) -> dict[str, object]:
        with self._lock:
            _request(request)
            root = self._root(run_id)
            self._directory(root)
            sealed = (root / "SHA256SUMS").exists()
            state = self._sessions.get(run_id)
            if state is None or sealed:
                state, _ = self._load(run_id)
            elif state.journal_identity != self._journal_identity((root / "phase-journal.jsonl").lstat()):
                raise ValueError("controller journal changed outside the capture service")
            if (type(peer_pid) is not int or type(peer_uid) is not int
                    or peer_pid != subject.pid or peer_uid != subject.uid
                    or subject.identity_key != state.subject.identity_key):
                raise ValueError("controller process lifetime or peer identity disagrees")
            if state.last_record is not None and request == state.last_record["request"]:
                if request["kind"] == "terminal":
                    self.verify(run_id) if sealed else self._seal(run_id, state)
                return self._ack(state)
            if sealed or (state.last_record is not None and state.last_record["request"]["kind"] == "terminal"):
                raise ValueError("controller capture is sealed")
            if request["sequence"] != state.count + 1:
                raise ValueError("controller capture request sequence disagrees")
            now = self._clock()
            if type(now) is not int or now <= state.last_time:
                raise ValueError("controller capture clock did not advance")
            record = {"schema_version": _EVENT, "run_id": run_id, "sequence": request["sequence"],
                      "evidence_kind": "proposed", "clock_domain_id": f"linux-boottime:{subject.boot_id}",
                      "observed_monotonic_ns": now, "previous_record_sha256": state.last_hash,
                      "request": request, "subject": subject.document()}
            payload = _canonical(record)
            if len(payload) > _MAX_LINE or state.offset + len(payload) > _MAX_JOURNAL:
                raise ValueError("controller capture journal capacity exceeded")
            descriptor = os.open(root / "phase-journal.jsonl", os.O_WRONLY | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0))
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX)
                metadata = os.fstat(descriptor)
                if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != self.trusted_uid
                        or stat.S_IMODE(metadata.st_mode) != 0o600 or metadata.st_size != state.offset):
                    raise ValueError("controller journal changed outside the capture service")
                if self._journal_identity(metadata) != state.journal_identity:
                    raise ValueError("controller journal changed outside the capture service")
                remaining = memoryview(payload)
                while remaining:
                    written = os.write(descriptor, remaining)
                    if written < 1:
                        raise OSError("short controller capture write")
                    remaining = remaining[written:]
                os.fsync(descriptor)
                state.journal_identity = self._journal_identity(os.fstat(descriptor))
            finally:
                os.close(descriptor)
            state.count += 1
            state.offset += len(payload)
            state.last_time, state.last_hash, state.last_record = now, _sha(payload), record
            self._sessions[run_id] = state
            if request["kind"] == "terminal":
                self._seal(run_id, state)
            return self._ack(state)

    def _summary(self, run_id: str, state: _Session) -> dict[str, object]:
        return {"schema_version": _SUMMARY, "run_id": run_id,
                "plan_sha256": state.enrollment["plan_sha256"], "record_count": state.count,
                "source_host": state.subject.source_host, "clock_domain_id": f"linux-boottime:{state.subject.boot_id}",
                "last_record_sha256": state.last_hash, "workflow_state": "proposals-only",
                "collector_runtime_sha256": self.runtime_sha256,
                "clock_source": "CLOCK_BOOTTIME",
                "full_workflow_qualified": False, "verification": "pass"}

    def _manifest(self, root: Path) -> bytes:
        return b"".join(f"{_sha(self._read(root / name, journal=name == 'phase-journal.jsonl'))}  {name}\n".encode()
                        for name in ("enrollment.json", "phase-journal.jsonl", "plan.json", "summary.json"))

    def _seal(self, run_id: str, state: _Session) -> None:
        root = self._root(run_id)
        os.chmod(root / "phase-journal.jsonl", 0o400)
        summary = _canonical(self._summary(run_id, state))
        if (root / "summary.json").exists():
            if self._read(root / "summary.json") != summary:
                raise ValueError("interrupted controller summary disagrees")
        else:
            self._write(root / "summary.json", summary)
        self._write(root / "SHA256SUMS", self._manifest(root))
        self.verify(run_id)
        self._sync_directories(root, root.parent)

    @staticmethod
    def _sync_directories(*directories: Path) -> None:
        for directory in directories:
            descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)

    def verify(self, run_id: str) -> dict[str, object]:
        with self._lock:
            root = self._root(run_id)
            if {path.name for path in root.iterdir()} != {"enrollment.json", "phase-journal.jsonl", "plan.json", "summary.json", "SHA256SUMS"}:
                raise ValueError("controller capture is not sealed")
            if stat.S_IMODE((root / "phase-journal.jsonl").lstat().st_mode) != 0o400:
                raise ValueError("sealed controller journal is not immutable")
            if self._read(root / "SHA256SUMS") != self._manifest(root):
                raise ValueError("controller capture manifest disagrees")
            state, _ = self._load(run_id)
            if state.last_record is None or state.last_record["request"]["kind"] != "terminal":
                raise ValueError("controller capture lacks a declared terminal proposal")
            report = self._summary(run_id, state)
            if self._read(root / "summary.json") != _canonical(report):
                raise ValueError("controller capture semantic replay disagrees")
            return report

    def proposals(self, run_id: str) -> tuple[StateChangeRecord, ...]:
        """Normalize declared stages only; never manufacture observed support."""
        self.verify(run_id)
        state, records = self._load(run_id)
        result = []
        previous = None
        for record in records:
            stage = WorkflowStageV02(record["request"]["stage"])
            if stage is previous:
                continue
            evidence = (RawEvidenceReference(f"controller-phase-capture:{run_id}", f"sha256:{_sha(_canonical(record))}"),)
            content = {"run_id": run_id, "source_host": state.subject.source_host,
                       "observed_monotonic_ns": record["observed_monotonic_ns"],
                       "previous_stage": None if previous is None else previous.value, "stage": stage.value}
            result.append(StateChangeRecord(
                envelope=CanonicalRecordEnvelope(
                    schema_version=STATE_CHANGE_SCHEMA_V02, record_type=RecordType.STATE_CHANGE,
                    record_id=canonical_record_id(schema_version=STATE_CHANGE_SCHEMA_V02,
                                                 producer_version="0.1", content=content, evidence=evidence),
                    run_id=run_id, producer_id="ambit-trusted-controller-capture", producer_version="0.1",
                    raw_evidence_references=evidence, observed_monotonic_time_ns=record["observed_monotonic_ns"],
                    source_host=state.subject.source_host, source_sequence=record["sequence"], clock_uncertainty_ns=0,
                ),
                subject=StateSubjectReference(StateSubjectType.RUN, run_id, f"run:{run_id}"),
                state_family=StateFamily.WORKFLOW, previous_state=previous, new_state=stage,
                evidence_kind=StateEvidenceKind.PROPOSED,
                proposer=InitiatorReference(InitiatorType.CONTROLLER, state.subject.process_identity,
                                           state.subject.process_identity), native_state=None,
            ))
            previous = stage
        return tuple(result)
