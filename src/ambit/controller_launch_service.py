"""Ordinary-user run selection over frozen, trusted controller launch profiles."""

from __future__ import annotations

import hashlib
import json
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from .controller_capture import ControllerCaptureStore, _canonical
from .controller_capture_launcher_linux import decode_controller_launch_plan, launch_controller


class ControllerLaunchService:
    """Bound concurrent launches independently from proposal receiver workers."""

    def __init__(self, *, store: ControllerCaptureStore, profile_root: Path,
                 runtime: Path, stopped: threading.Event) -> None:
        store._directory(profile_root)
        self.store, self.profile_root, self.runtime, self.stopped = store, profile_root, runtime, stopped
        self._pool = ThreadPoolExecutor(max_workers=2)
        self._slots = threading.BoundedSemaphore(2)
        self._lock = threading.Lock()
        self._runs: dict[str, Future[dict[str, object]]] = {}

    def close(self) -> None:
        self.stopped.set()
        self._pool.shutdown(wait=True, cancel_futures=True)

    def _launch(self, path: Path, digest: str) -> dict[str, object]:
        try:
            return launch_controller(store=self.store, launch_plan=path, launch_plan_sha256=digest,
                                     runtime=self.runtime, stop_event=self.stopped)
        finally:
            self._slots.release()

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
