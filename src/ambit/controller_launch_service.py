"""Ordinary-user run selection over frozen, trusted controller launch profiles."""

from __future__ import annotations

import hashlib
import json
import sys
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import decode_controller_launch_plan, launch_controller
from .controller_capture_transport import handle_controller_capture_request
from .controller_credential_lifecycle import capture_controller_credential_boundary
from .controller_scheduler_inventory import handle_inventory_request, DEFAULT_ROOT as INVENTORY_ROOT


class ControllerLaunchService:
    """Bound concurrent launches independently from proposal receiver workers."""

    def __init__(self, *, store: ControllerCaptureStore, profile_root: Path,
                 runtime: Path, stopped: threading.Event, inventory_root: Path = INVENTORY_ROOT) -> None:
        store._directory(profile_root)
        self.store, self.profile_root, self.runtime, self.stopped = store, profile_root, runtime, stopped
        self.inventory_root = inventory_root
        self._pool = ThreadPoolExecutor(max_workers=2)
        self._slots = threading.BoundedSemaphore(2)
        self._lock = threading.Lock()
        self._runs: dict[str, Future[dict[str, object]]] = {}
        self._proposal_locks: dict[str, threading.Lock] = {}

    def record(self, *, payload: bytes, peer_pid: int, peer_uid: int) -> bytes:
        """Serialize a run's proposals through snapshot acknowledgement, not other runs."""
        value = json.loads(payload)
        if isinstance(value, dict) and value.get("action") == "probe":
            return handle_controller_capture_request(store=self.store, peer_pid=peer_pid, peer_uid=peer_uid, payload=payload)
        if not isinstance(value, dict) or not isinstance(value.get("run_id"), str):
            raise ValueError("controller proposal selector is invalid")
        run_id = value["run_id"]
        self.store._root(run_id)
        if self.store.registry.load(run_id).execution_uid != peer_uid:
            raise ValueError("controller proposal requester is not authorized")
        path = self.profile_root / (run_id + ".json")
        source = self.store._read(path)
        profile = decode_controller_launch_plan(source)
        if profile["run_id"] != run_id or profile["schema_version"] != "ambit.controller-launch-plan/v0.6":
            raise ValueError("live controller proposals require the exact v0.6 profile")
        digest = hashlib.sha256(source).hexdigest()
        with self._proposal_lock(run_id):
            if (Path(profile["output_directory"]) / "task-exit.json").exists():
                raise ValueError("controller proposal arrived after observed exit")
            session, _records = self.store._load(run_id)
            if session.enrollment["launch_plan_sha256"] != digest:
                raise ValueError("controller proposal launch binding disagrees")
            return handle_controller_capture_request(store=self.store, peer_pid=peer_pid, peer_uid=peer_uid, payload=payload,
                after_record=lambda selected, request, receipt: capture_controller_credential_boundary(
                    store=self.store, launch_plan=path, launch_plan_sha256=digest, request=request, receipt=receipt))

    def _proposal_lock(self, run_id: str) -> threading.Lock:
        with self._lock:
            return self._proposal_locks.setdefault(run_id, threading.Lock())

    def inventory_request(self, *, payload: bytes, peer_pid: int, peer_uid: int) -> bytes:
        value = json.loads(payload)
        if not isinstance(value, dict) or not isinstance(value.get('run_id'), str):
            raise ValueError('scheduler inventory run selector is invalid')
        run_id = value['run_id']
        self.store._root(run_id)
        return handle_inventory_request(store=self.store, root=self.inventory_root / run_id,
            peer_pid=peer_pid, peer_uid=peer_uid, payload=payload)

    def close(self) -> None:
        self.stopped.set()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def _launch(self, path: Path, digest: str) -> dict[str, object]:
        try:
            return launch_controller(store=self.store, launch_plan=path, launch_plan_sha256=digest,
                                     runtime=self.runtime, stop_event=self.stopped,
                                     proposal_lock=self._proposal_lock(path.stem))
        except Exception as error:
            try:
                self._report_launch_exception(path, digest, error)
            except Exception:
                # Diagnostics cannot hide the original failure or retry work.
                pass
            raise
        finally:
            self._slots.release()

    def _report_launch_exception(self, path: Path, digest: str, error: Exception) -> None:
        """Write bounded source locations to the private receiver stderr only."""
        frames = []
        trace = error.__traceback__
        while trace is not None:
            frame = trace.tb_frame
            frames.append({'module': str(frame.f_globals.get('__name__', 'unknown'))[:80],
                           'function': frame.f_code.co_name[:80], 'line': trace.tb_lineno})
            frames = frames[-8:]
            trace = trace.tb_next
        errno = getattr(error, 'errno', None)
        report = {'schema_version': 'ambit.controller-launch-diagnostic/v0.1',
                  'run_id': path.stem, 'launch_plan_sha256': digest,
                  'runtime_sha256': self.store.runtime_sha256,
                  'exception_type': type(error).__name__[:80],
                  'errno': errno if type(errno) is int else None,
                  'frames': frames, 'workload_outcome': 'not-established'}
        # No exception messages, frame locals, argv, environment or secret values.
        sys.stderr.write(_canonical(report).decode('utf-8'))
        sys.stderr.flush()

    def handle(self, *, payload: bytes, peer_uid: int) -> bytes:
        value = json.loads(payload)
        if (not isinstance(value, dict) or set(value) != {"schema_version", "run_id", "action"}
                or value.get("schema_version") != "ambit.controller-launch-request/v0.1"
                or value.get("action") not in {"start", "status"} or _canonical(value) != payload):
            raise ValueError("controller launch request is invalid")
        run_id = value["run_id"]
        self.store._root(run_id)  # Validate the selector before constructing any path.
        plan = self.store.registry.load(run_id)
        if type(peer_uid) is not int or peer_uid != plan.execution_uid:
            raise ValueError("requesting UID is not authorized for this frozen run")
        path = self.profile_root / (run_id + ".json")
        payload = self.store._read(path)
        profile = decode_controller_launch_plan(payload)
        if profile["run_id"] != run_id:
            raise ValueError("controller launch profile run disagrees")
        with self._lock:
            future = self._runs.get(run_id)
            if future is None and value["action"] == "start":
                if self.store._root(run_id).exists():
                    raise ValueError("controller is already enrolled; no automatic relaunch")
                if not self._slots.acquire(blocking=False):
                    raise ValueError("controller launch concurrency limit reached")
                try:
                    future = self._pool.submit(self._launch, path, hashlib.sha256(payload).hexdigest())
                    self._runs[run_id] = future
                except BaseException:
                    self._slots.release()
                    raise
            disposition = "not-started" if future is None else "running"
            result = None
            if future is not None and future.done():
                if future.exception() is not None:
                    disposition = "launch-failed"
                else:
                    disposition, result = "completed", future.result()
            elif future is None and self.store._root(run_id).exists():
                disposition = "enrolled-replay-required"
        return _canonical({"schema_version": "ambit.controller-launch-response/v0.1", "run_id": run_id,
                           "disposition": disposition, "result": result, "full_workflow_qualified": False})
