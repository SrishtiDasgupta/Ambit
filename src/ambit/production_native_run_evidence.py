"""Replayable all-step native evidence custody through trusted source adapters."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import multiprocessing
import os
import re
import stat
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Protocol

from .production_native_run_registry import (
    ProductionNativeRunBinding, ProductionNativeRunRegistry,
    assess_production_native_step_selection, decode_production_native_run_binding,
    decode_production_native_run_plan, encode_production_native_run_binding,
    encode_production_native_run_plan,
)
from .runtime_implementation_identity import require_loaded_module_source


SCHEMA = "ambit.production-native-run-evidence/v0.2"
_MODULE = "src.ambit.production_native_run_evidence"
_ROOT = {"SHA256SUMS", "plan.json", "bindings", "steps", "summary.json",
         "implementation.py", "adapter.py"}


class NativeRunEvidenceError(ValueError):
    """Raised when an all-step evidence package cannot be independently replayed."""


class NativeStepEvidenceAdapter(Protocol):
    """Trusted code translating one registered step into replayable evidence.

    Reports must carry the exact plan/binding SHA-256 values as
    native_run_plan_sha256 and native_run_binding_sha256 as well as run, step,
    job, node and rank counts. The adapter must derive these through replay.
    """

    adapter_id: str

    def create(self, *, plan_payload: bytes, binding_payload: bytes,
               destination: Path) -> dict[str, object]: ...

    def verify(self, directory: Path) -> dict[str, object]: ...


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _identity(value: os.stat_result) -> tuple[int, ...]:
    return (value.st_dev, value.st_ino, value.st_size, value.st_mode, value.st_mtime_ns, value.st_ctime_ns)


def _file(path: Path, *, read: bool = False) -> bytes | str:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise NativeRunEvidenceError("unsafe package file")
        if read and before.st_size > 8 * 1024 * 1024:
            raise NativeRunEvidenceError("metadata file is oversized")
        digest = hashlib.sha256()
        chunks = []
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
            if read:
                chunks.append(chunk)
        if _identity(before) != _identity(os.fstat(stream.fileno())):
            raise NativeRunEvidenceError("package file changed during read")
    return b"".join(chunks) if read else digest.hexdigest()


def _read(path: Path) -> bytes:
    value = _file(path, read=True)
    assert isinstance(value, bytes)
    return value


def _write(path: Path, payload: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _module_source(module: str) -> bytes:
    spec = importlib.util.find_spec(module)
    if spec is None or spec.loader is None or spec.origin is None or not hasattr(spec.loader, "get_data"):
        raise NativeRunEvidenceError("adapter implementation cannot be resolved")
    return require_loaded_module_source(module_name=module,
                                       declared_payload=spec.loader.get_data(spec.origin))


def _adapter_source(adapter: NativeStepEvidenceAdapter) -> bytes:
    if not isinstance(adapter.adapter_id, str) or re.fullmatch(r"[a-z][a-z0-9._-]*", adapter.adapter_id) is None:
        raise NativeRunEvidenceError("adapter identity is invalid")
    return _module_source(type(adapter).__module__)


def _manifest(root: Path, *, include_root_manifest: bool = False) -> bytes:
    entries = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise NativeRunEvidenceError("package contains a symlink")
        relative = path.relative_to(root).as_posix()
        if "\n" in relative or "\r" in relative:
            raise NativeRunEvidenceError("package member name cannot be represented in a manifest")
        if path.is_file() and (relative != "SHA256SUMS" or include_root_manifest):
            entries.append(f"{_file(path)}  {relative}\n")
        elif not path.is_dir() and (relative != "SHA256SUMS" or include_root_manifest):
            raise NativeRunEvidenceError("package contains a non-regular entry")
    return "".join(entries).encode()


def _name(binding: ProductionNativeRunBinding) -> str:
    return f"attempt-{binding.attempt_ordinal:06d}-step-{binding.step_number:06d}"


def _check_report(binding: ProductionNativeRunBinding, report: dict[str, object],
                  plan_sha256: str) -> None:
    expected = {"run_id": binding.run_id, "job_id": binding.job_id,
                "step_number": binding.step_number, "node_count": len(binding.allocated_nodes),
                "task_identity_count": binding.expected_task_count, "verification": "pass",
                "native_run_plan_sha256": plan_sha256,
                "native_run_binding_sha256": hashlib.sha256(
                    encode_production_native_run_binding(binding)).hexdigest()}
    if (not isinstance(report, dict)
            or any(type(report.get(key)) is not type(value) or report.get(key) != value
                   for key, value in expected.items())):
        raise NativeRunEvidenceError("step replay identity, topology or qualification disagrees")


def _step(adapter: NativeStepEvidenceAdapter, binding: ProductionNativeRunBinding,
          destination: Path, plan_payload: bytes | None, plan_sha256: str) -> dict[str, object]:
    try:
        if plan_payload is not None:
            created = adapter.create(plan_payload=plan_payload,
                                     binding_payload=encode_production_native_run_binding(binding),
                                     destination=destination)
        tree_before = hashlib.sha256(_manifest(destination, include_root_manifest=True)).hexdigest()
        report = adapter.verify(destination)
        _check_report(binding, report, plan_sha256)
        if plan_payload is not None and created != report:
            raise NativeRunEvidenceError("created step differs from independent replay")
        tree_after = hashlib.sha256(_manifest(destination, include_root_manifest=True)).hexdigest()
        if tree_before != tree_after:
            raise NativeRunEvidenceError("step bytes changed during semantic replay")
        return {"attempt_ordinal": binding.attempt_ordinal, "job_id": binding.job_id,
                "step_number": binding.step_number, "directory": _name(binding),
                "binding_sha256": hashlib.sha256(encode_production_native_run_binding(binding)).hexdigest(),
                "step_tree_sha256": tree_after,
                "source_summary": report}
    except Exception as exc:
        raise NativeRunEvidenceError(
            f"step {binding.attempt_ordinal}:{binding.step_number} replay failed: "
            f"{type(exc).__name__}: {str(exc)[:1024]}"
        ) from exc


def _steps(adapter: NativeStepEvidenceAdapter, bindings: tuple[ProductionNativeRunBinding, ...],
           root: Path, workers: int, plan_payload: bytes | None,
           plan_sha256: str) -> list[dict[str, object]]:
    if isinstance(workers, bool) or not isinstance(workers, int) or not 1 <= workers <= 64:
        raise NativeRunEvidenceError("worker limit must be an integer from 1 to 64")
    if not bindings:
        raise NativeRunEvidenceError("no registered steps are available")
    if workers == 1:
        return [_step(adapter, binding, root / _name(binding), plan_payload, plan_sha256)
                for binding in bindings]
    with ProcessPoolExecutor(max_workers=min(workers, len(bindings)),
                             mp_context=multiprocessing.get_context("spawn")) as executor:
        futures = [executor.submit(_step, adapter, binding, root / _name(binding), plan_payload, plan_sha256)
                   for binding in bindings]
        try:
            return [future.result() for future in futures]
        except Exception as exc:
            for future in futures:
                future.cancel()
            raise NativeRunEvidenceError("all-step replay failed; no subset is publishable") from exc


def _summary(plan_payload: bytes, adapter: NativeStepEvidenceAdapter,
             steps: list[dict[str, object]], runtime_sha256: str) -> dict[str, object]:
    if not isinstance(runtime_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", runtime_sha256) is None:
        raise NativeRunEvidenceError("runtime digest is invalid")
    plan = decode_production_native_run_plan(plan_payload)
    coverage = getattr(adapter, "coverage", "all-registered-step-sources")
    if coverage not in {"all-registered-step-sources", "all-registered-step-derived"}:
        raise NativeRunEvidenceError("adapter coverage is unsupported")
    return {"schema_version": SCHEMA, "run_id": plan.run_id, "task_id": plan.task_id,
            "plan_sha256": hashlib.sha256(plan_payload).hexdigest(),
            "adapter_id": adapter.adapter_id, "runtime_sha256": runtime_sha256,
            "step_count": len(steps), "steps": steps,
            "coverage": coverage, "full_workflow_qualified": False,
            "scheduler_reconciliation": "pending",
            "controller_scheduler_evidence": "separate-source-required",
            "verification": "pass"}


def create_native_run_evidence(
    *, registry: ProductionNativeRunRegistry, run_id: str, destination: Path,
    adapter: NativeStepEvidenceAdapter, runtime_sha256: str, max_workers: int = 2,
) -> dict[str, object]:
    """Import and replay every actual registered step; retain failures privately."""
    if isinstance(max_workers, bool) or not isinstance(max_workers, int) or not 1 <= max_workers <= 64:
        raise NativeRunEvidenceError("worker limit must be an integer from 1 to 64")
    if not isinstance(runtime_sha256, str) or re.fullmatch(r"[0-9a-f]{64}", runtime_sha256) is None:
        raise NativeRunEvidenceError("runtime digest is invalid")
    if not destination.is_absolute() or ".." in destination.parts or destination.parent.is_symlink():
        raise NativeRunEvidenceError("destination is unsafe")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    stage = destination.with_name(destination.name + ".partial")
    if stage.exists() or stage.is_symlink():
        raise FileExistsError(stage)
    plan = registry.load(run_id)
    bindings = registry.load_bindings(run_id)
    assess_production_native_step_selection(plan=plan, registered=bindings, selected=bindings)
    plan_payload = encode_production_native_run_plan(plan)
    adapter_source = _adapter_source(adapter)
    if not bindings:
        raise NativeRunEvidenceError("no registered steps are available")
    stage.mkdir(mode=0o700)
    (stage / "bindings").mkdir(mode=0o700)
    (stage / "steps").mkdir(mode=0o700)
    _write(stage / "plan.json", plan_payload)
    _write(stage / "implementation.py", _module_source(_MODULE))
    _write(stage / "adapter.py", adapter_source)
    for binding in bindings:
        _write(stage / "bindings" / (_name(binding) + ".json"), encode_production_native_run_binding(binding))
    try:
        steps = _steps(adapter, bindings, stage / "steps", max_workers, plan_payload,
                       hashlib.sha256(plan_payload).hexdigest())
    except Exception as exc:
        causes = []
        current: BaseException | None = exc
        while current is not None and len(causes) < 8:
            causes.append({"type": type(current).__name__, "detail": str(current)[:1024]})
            current = current.__cause__
        _write(stage / "failure.json", _canonical({"phase": "step-source-materialization", "causes": causes}))
        raise
    if plan != registry.load(run_id) or bindings != registry.load_bindings(run_id):
        raise NativeRunEvidenceError("registry changed during all-step import")
    result = _summary(plan_payload, adapter, steps, runtime_sha256)
    _write(stage / "summary.json", _canonical(result))
    _write(stage / "SHA256SUMS", _manifest(stage))
    # Every child has already passed independent semantic replay over a stable
    # exact tree. Reuse that result only inside this transaction, conditioned on
    # unchanged content, controls, implementation and trusted registry anchors.
    for step in steps:
        if hashlib.sha256(_manifest(stage / "steps" / str(step["directory"]),
                                   include_root_manifest=True)).hexdigest() != step["step_tree_sha256"]:
            raise NativeRunEvidenceError("replayed step bytes changed before publication")
    if ({path.name for path in stage.iterdir()} != _ROOT
            or {path.name for path in (stage / "steps").iterdir()} != {_name(item) for item in bindings}
            or {path.name for path in (stage / "bindings").iterdir()}
            != {_name(item) + ".json" for item in bindings}
            or plan != registry.load(run_id) or bindings != registry.load_bindings(run_id)
            or _read(stage / "plan.json") != plan_payload
            or any(_read(stage / "bindings" / (_name(item) + ".json"))
                   != encode_production_native_run_binding(item) for item in bindings)
            or _read(stage / "adapter.py") != _adapter_source(adapter)
            or _read(stage / "implementation.py") != _module_source(_MODULE)
            or _read(stage / "summary.json") != _canonical(result)
            or _read(stage / "SHA256SUMS") != _manifest(stage)):
        raise NativeRunEvidenceError("all-step prepublication content binding disagrees")
    # Reserve the final boundary exclusively. Its manifest is the publication
    # marker and is linked last; readers reject any interrupted unsealed boundary.
    destination.mkdir(mode=0o700)
    for path in tuple(stage.iterdir()):
        if path.name != "SHA256SUMS":
            path.rename(destination / path.name)
    _sync_directory(destination)
    os.link(stage / "SHA256SUMS", destination / "SHA256SUMS")
    _sync_directory(destination)
    _sync_directory(destination.parent)
    (stage / "SHA256SUMS").unlink()
    stage.rmdir()
    return result


def verify_native_run_evidence(
    *, destination: Path, registry: ProductionNativeRunRegistry,
    adapter: NativeStepEvidenceAdapter, runtime_sha256: str, max_workers: int = 2,
) -> dict[str, object]:
    """Replay nested step packages and prove exact retained binding coverage."""
    if (not destination.is_absolute() or destination.is_symlink() or not destination.is_dir()
            or {path.name for path in destination.iterdir()} != _ROOT):
        raise NativeRunEvidenceError("invalid all-step package boundary")
    if _read(destination / "SHA256SUMS") != _manifest(destination):
        raise NativeRunEvidenceError("all-step manifest disagrees")
    require_loaded_module_source(module_name=_MODULE, declared_payload=_read(destination / "implementation.py"))
    if _read(destination / "adapter.py") != _adapter_source(adapter):
        raise NativeRunEvidenceError("adapter implementation disagrees")
    plan_payload = _read(destination / "plan.json")
    plan = decode_production_native_run_plan(plan_payload)
    bindings = tuple(decode_production_native_run_binding(_read(path))
                     for path in sorted((destination / "bindings").iterdir()))
    assess_production_native_step_selection(plan=plan, registered=bindings, selected=bindings)
    if plan != registry.load(plan.run_id) or bindings != registry.load_bindings(plan.run_id):
        raise NativeRunEvidenceError("retained plan or step inventory disagrees with trusted registry")
    if tuple(_name(item) for item in bindings) != tuple(sorted(_name(item) for item in bindings)):
        raise NativeRunEvidenceError("binding order is invalid")
    if ({p.name for p in (destination / "bindings").iterdir()}
            != {_name(item) + ".json" for item in bindings}
            or {p.name for p in (destination / "steps").iterdir()} != {_name(item) for item in bindings}):
        raise NativeRunEvidenceError("step and binding inventories disagree")
    result = _summary(plan_payload, adapter,
                      _steps(adapter, bindings, destination / "steps", max_workers, None,
                             hashlib.sha256(plan_payload).hexdigest()), runtime_sha256)
    if plan != registry.load(plan.run_id) or bindings != registry.load_bindings(plan.run_id):
        raise NativeRunEvidenceError("trusted registry changed during replay")
    if _read(destination / "summary.json") != _canonical(result):
        raise NativeRunEvidenceError("all-step summary disagrees with semantic replay")
    return result
