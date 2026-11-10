"""Source-replayed, disk-spooled task classification for arbitrary workloads."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .authority_observation_stream_federation import AuthorityStreamSource
from .dynamic_authority_binding_package import verify_dynamic_authority_binding_package
from .production_native_run_evidence import _file, _module_source, _read, _sync_directory, _write
from .schemas.workflow_state import WorkflowStateTimelineSet
from .storage.json_dynamic_authority_bindings import decode_dynamic_authority_bindings
from .storage.json_task_authority import decode_authority_bindings, decode_task_authority_contract, encode_authority_bindings
from .storage.json_workflow_state import encode_workflow_state_timeline_set
from .task_authority_stream import _canonical, evaluate_authority_streams
from .workflow_state_package import verify_workflow_state_package


_SCHEMA = "ambit.task-authority-stream-input/v0.1"
_FILES = {"source-binding.json", "task-authority-contract.json", "authority-bindings.json",
          "workflow-state-timelines.json", "classifications.jsonl", "summary.json"}
_SOURCE_FIELDS = {"schema_version", "run_id", "task_id", "contract_sha256", "bindings_sha256", "runtime_sha256",
                  "adapter_id", "implementations", "bindings_source", "workflow_sources", "observation_sources", "upstream_provenance"}


@dataclass(frozen=True)
class DynamicBindingsPackageSource:
    directory: Path
    manifest_sha256: str


@dataclass(frozen=True)
class WorkflowStatePackageSource:
    directory: Path
    manifest_sha256: str


@dataclass(frozen=True)
class ReplayedTaskAuthoritySources:
    run_id: str
    task_id: str
    contract_sha256: str
    streams: tuple[AuthorityStreamSource, ...]
    provenance: dict[str, object]


class TaskAuthorityStreamSourceAdapter(Protocol):
    """Registered trusted code must replay original sources, not a claimed ledger."""

    adapter_id: str

    def replay(self, *, run_id: str, task_id: str, contract_sha256: str) -> ReplayedTaskAuthoritySources: ...


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _digest(value: object) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("task authority input digest is invalid")


def _directory(root: Path) -> None:
    metadata = root.lstat()
    if (not root.is_absolute() or ".." in root.parts or not stat.S_ISDIR(metadata.st_mode)
            or metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) != 0o700):
        raise ValueError("task authority package directory is unsafe")


def _manifest(root: Path) -> bytes:
    if {path.name for path in root.iterdir()} - {"SHA256SUMS"} != _FILES:
        raise ValueError("task authority package inventory disagrees")
    lines = []
    for name in sorted(_FILES):
        metadata = (root / name).lstat()
        if (not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.geteuid()
                or metadata.st_nlink != 1 or stat.S_IMODE(metadata.st_mode) != 0o400):
            raise ValueError("task authority package file is unsafe")
        lines.append(f"{_file(root / name)}  {name}\n")
    return "".join(lines).encode()


def _implementations(adapter: TaskAuthorityStreamSourceAdapter, reconstructor_path: Path) -> dict[str, str]:
    if not isinstance(adapter.adapter_id, str) or re.fullmatch(r"[a-z][a-z0-9._-]*", adapter.adapter_id) is None:
        raise ValueError("task authority adapter identity is invalid")
    modules = {"adapter": type(adapter).__module__, "evaluator": "src.ambit.task_authority_evaluator",
               "stream": "src.ambit.task_authority_stream", "package": __name__,
               "reconstructor": "src.ambit.workflow_state_reconstruction",
               "dynamic_bindings": "src.ambit.dynamic_authority_binding_package"}
    implementations = {key: _sha(_module_source(module)) for key, module in modules.items()}
    if _file(reconstructor_path) != implementations["reconstructor"]:
        raise ValueError("workflow reconstructor source disagrees with loaded implementation")
    return implementations


def _source_marker(directory: Path, expected: str) -> bytes:
    _digest(expected)
    if not directory.is_absolute() or ".." in directory.parts or directory.is_symlink():
        raise ValueError("authority source directory is invalid")
    marker = _read(directory / "SHA256SUMS")
    if _sha(marker) != expected:
        raise ValueError("authority source manifest digest disagrees")
    return marker


def _recheck_source(directory: Path, expected: str) -> None:
    marker = _source_marker(directory, expected)
    for line in marker.splitlines():
        digest, name = line.decode("ascii").split("  ", 1)
        if Path(name).name != name or name in {".", ".."} or _file(directory / name) != digest:
            raise ValueError("authority source member changed during evaluation")


def _bindings(source: DynamicBindingsPackageSource, run_id: str, contract_payload: bytes) -> tuple[bytes, dict[str, object]]:
    if not isinstance(source, DynamicBindingsPackageSource):
        raise ValueError("replayable dynamic bindings package is required")
    before = _source_marker(source.directory, source.manifest_sha256)
    receipt = verify_dynamic_authority_binding_package(source.directory)
    resolved = decode_dynamic_authority_bindings(_read(source.directory / "dynamic-bindings.json"))
    contract = decode_task_authority_contract(contract_payload)
    if (receipt.get("status") != "dynamic-authority-bindings-complete" or receipt.get("complete") is not True
            or resolved.complete is not True or resolved.run_id != run_id or resolved.task_id != contract.task_id
            or resolved.contract_sha256 != _sha(contract_payload)
            or _read(source.directory / "task-contract.json") != contract_payload
            or before != _source_marker(source.directory, source.manifest_sha256)):
        raise ValueError("dynamic bindings run, task or frozen contract disagrees")
    return encode_authority_bindings(resolved.bindings), {"directory": str(source.directory), "manifest_sha256": source.manifest_sha256}


def _states(sources: tuple[WorkflowStatePackageSource, ...], run_id: str,
            reconstructor_path: Path) -> tuple[WorkflowStateTimelineSet, list[dict[str, object]]]:
    if (not isinstance(sources, tuple) or not sources
            or any(not isinstance(item, WorkflowStatePackageSource) for item in sources)):
        raise ValueError("workflow source packages are required")
    timelines, receipts = [], []
    keys = set()
    for source in sources:
        _digest(source.manifest_sha256)
        if (not source.directory.is_absolute() or ".." in source.directory.parts
                or source.directory.is_symlink()):
            raise ValueError("workflow source directory is invalid")
        marker = _read(source.directory / "SHA256SUMS")
        if _sha(marker) != source.manifest_sha256:
            raise ValueError("workflow source manifest digest disagrees")
        result = verify_workflow_state_package(directory=source.directory, reconstructor_path=reconstructor_path)
        timeline = result.timeline
        key = (timeline.intervals[0].source_host, timeline.clock_domain_id)
        if timeline.run_id != run_id or key in keys:
            raise ValueError("workflow run or host-clock coverage disagrees")
        if marker != _read(source.directory / "SHA256SUMS"):
            raise ValueError("workflow source manifest changed during replay")
        keys.add(key)
        timelines.append(timeline)
        receipts.append({"directory": str(source.directory), "manifest_sha256": source.manifest_sha256,
                         "source_host": key[0], "clock_domain_id": key[1]})
    timelines.sort(key=lambda item: (item.intervals[0].source_host, item.clock_domain_id))
    receipts.sort(key=lambda item: (item["source_host"], item["clock_domain_id"]))
    return WorkflowStateTimelineSet(run_id=run_id, timelines=tuple(timelines)), receipts


def _build(*, adapter: TaskAuthorityStreamSourceAdapter, run_id: str, contract_payload: bytes,
           bindings_source: DynamicBindingsPackageSource, workflow_sources: tuple[WorkflowStatePackageSource, ...], reconstructor_path: Path,
           runtime_sha256: str, output: Path, scratch_root: Path | None) -> dict[str, object]:
    _digest(runtime_sha256)
    implementations = _implementations(adapter, reconstructor_path)
    bindings_payload, binding_receipt = _bindings(bindings_source, run_id, contract_payload)
    contract, bindings = decode_task_authority_contract(contract_payload), decode_authority_bindings(bindings_payload)
    if bindings.run_id != run_id:
        raise ValueError("authority bindings run identity disagrees")
    inputs = adapter.replay(run_id=run_id, task_id=contract.task_id, contract_sha256=_sha(contract_payload))
    if (not isinstance(inputs, ReplayedTaskAuthoritySources) or inputs.run_id != run_id
            or inputs.task_id != contract.task_id or inputs.contract_sha256 != _sha(contract_payload)
            or not isinstance(inputs.provenance, dict)):
        raise ValueError("replayed authority source identity disagrees")
    timeline, states = _states(workflow_sources, run_id, reconstructor_path)
    report = evaluate_authority_streams(contract=contract, bindings=bindings, timeline=timeline,
        sources=inputs.streams, output=output / "classifications.jsonl", scratch_root=scratch_root)
    source = {"schema_version": _SCHEMA, "run_id": run_id, "task_id": contract.task_id,
        "contract_sha256": _sha(contract_payload), "bindings_sha256": _sha(bindings_payload),
        "runtime_sha256": runtime_sha256, "adapter_id": adapter.adapter_id, "implementations": implementations,
        "bindings_source": binding_receipt, "workflow_sources": states, "observation_sources": [{"label": value.label, "path": str(value.path),
            "sha256": value.sha256, "observation_count": value.observation_count}
            for value in sorted(inputs.streams, key=lambda item: item.label)], "upstream_provenance": inputs.provenance}
    report = {**report, "source_admission": "upstream-semantic-replay", "platform_admission": "separate-required",
              "workflow_source_count": len(states), "observation_source_count": len(inputs.streams),
              "runtime_sha256": runtime_sha256, "verification": "pass"}
    # Recheck source bytes after computation without repeating expensive upstream
    # semantic replay in the same transaction. Independent verify always replays.
    for stream in inputs.streams:
        if _file(stream.path) != stream.sha256:
            raise ValueError("authority stream changed during evaluation")
    # State/binding packages are small control data: bind every original member.
    for state in (*workflow_sources, bindings_source):
        _recheck_source(state.directory, state.manifest_sha256)
    if implementations != _implementations(adapter, reconstructor_path):
        raise ValueError("authority evaluator implementation changed during evaluation")
    for name, payload in (("source-binding.json", _canonical(source)), ("task-authority-contract.json", contract_payload),
                          ("authority-bindings.json", bindings_payload), ("workflow-state-timelines.json", encode_workflow_state_timeline_set(timeline)),
                          ("summary.json", _canonical(report))):
        _write(output / name, payload)
    return report


def materialize_task_authority_stream_package(
    *, adapter: TaskAuthorityStreamSourceAdapter, run_id: str, contract_path: Path, expected_contract_sha256: str,
    bindings_source: DynamicBindingsPackageSource, workflow_sources: tuple[WorkflowStatePackageSource, ...],
    reconstructor_path: Path, runtime_sha256: str, destination: Path, scratch_root: Path | None = None,
) -> dict[str, object]:
    """Replay upstream sources once, classify, and seal a fresh immutable package.

    Adapter code is supplied by trusted application code, not loaded from input
    documents. Failed prefixes are retained unsealed and cannot be overwritten.
    """
    _directory(destination.parent)
    if not destination.is_absolute() or ".." in destination.parts:
        raise ValueError("task authority destination is invalid")
    partial = destination.with_name(destination.name + ".partial")
    for path in (destination, partial):
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
    _digest(expected_contract_sha256)
    contract_payload = _read(contract_path)
    if _sha(contract_payload) != expected_contract_sha256:
        raise ValueError("task authority contract digest disagrees")
    partial.mkdir(mode=0o700)
    report = _build(adapter=adapter, run_id=run_id, contract_payload=contract_payload, bindings_source=bindings_source,
        workflow_sources=workflow_sources, reconstructor_path=reconstructor_path, runtime_sha256=runtime_sha256,
        output=partial, scratch_root=scratch_root)
    if _read(contract_path) != contract_payload:
        raise ValueError("authority contract changed during evaluation")
    marker = _manifest(partial)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    _write(partial / "SHA256SUMS", marker)
    _sync_directory(partial)
    os.rename(partial, destination)
    _sync_directory(destination.parent)
    return {**report, "package": str(destination), "manifest_sha256": _sha(marker)}


def verify_task_authority_stream_package(
    *, directory: Path, expected_manifest_sha256: str, adapter: TaskAuthorityStreamSourceAdapter,
    reconstructor_path: Path, runtime_sha256: str, scratch_root: Path | None = None,
) -> dict[str, object]:
    """Replay original sources and reproduce all classified output, including counts."""
    _digest(expected_manifest_sha256)
    _directory(directory)
    if {path.name for path in directory.iterdir()} != _FILES | {"SHA256SUMS"}:
        raise ValueError("task authority package is not sealed")
    marker = _read(directory / "SHA256SUMS")
    if _sha(marker) != expected_manifest_sha256 or marker != _manifest(directory):
        raise ValueError("task authority package manifest disagrees")
    payload = _read(directory / "source-binding.json")
    source = json.loads(payload)
    if (not isinstance(source, dict) or set(source) != _SOURCE_FIELDS or _canonical(source) != payload
            or source["schema_version"] != _SCHEMA or source["runtime_sha256"] != runtime_sha256
            or source["adapter_id"] != adapter.adapter_id):
        raise ValueError("task authority input or runtime binding disagrees")
    workflows = tuple(WorkflowStatePackageSource(Path(value["directory"]), value["manifest_sha256"])
                      for value in source["workflow_sources"])
    binding_source = DynamicBindingsPackageSource(Path(source["bindings_source"]["directory"]), source["bindings_source"]["manifest_sha256"])
    contract_payload, bindings_payload = _read(directory / "task-authority-contract.json"), _read(directory / "authority-bindings.json")
    if _sha(contract_payload) != source["contract_sha256"] or _sha(bindings_payload) != source["bindings_sha256"]:
        raise ValueError("task authority contract or bindings source disagrees")
    with tempfile.TemporaryDirectory(prefix="ambit-authority-replay-", dir=scratch_root) as scratch:
        root = Path(scratch)
        report = _build(adapter=adapter, run_id=source["run_id"], contract_payload=contract_payload,
            bindings_source=binding_source, workflow_sources=workflows, reconstructor_path=reconstructor_path,
            runtime_sha256=runtime_sha256, output=root, scratch_root=scratch_root)
        if _manifest(root) != marker:
            raise ValueError("task authority stream semantic replay disagrees")
    if marker != _manifest(directory):
        raise ValueError("task authority package changed during replay")
    return {**report, "package": str(directory), "manifest_sha256": expected_manifest_sha256}
