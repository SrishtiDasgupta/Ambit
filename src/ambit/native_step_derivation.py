"""Replay imported native steps into canonical streams and worker observations.

All task identities come from the frozen imported plan. Scheduler/controller
observations are a separate run-level source, never replicated per worker step.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import replace
from pathlib import Path

from .lammps_native_stream_canonicalization import _channel_functions, _channel_result
from .lammps_native_rank_process_binding import _derive_node, _native_identity_evidence
from .lammps_native_execution_authority import _derive as derive_execution
from .lammps_native_resource_authority import _derive as derive_resources, _AuthorityObservationSpool
from .native_step_derivation_context import NativeStepDerivationContext
from .production_native_authority_binding_inputs import (
    decode_native_identity_evidence_set, encode_native_identity_evidence_set,
)
from .production_native_run_evidence import _canonical, _file, _manifest, _read, _write
from .production_native_step_import import verify_native_step_import
from .storage.json_task_authority import encode_authority_observations


SCHEMA = "ambit.native-step-derivation/v0.1"
_ROOT = {"SHA256SUMS", "source-binding.json", "summary.json", "canonical", "ranks",
         "execution-observations.jsonl", "resource-observations.jsonl", "normalized-operations"}


def _digest(path: Path) -> str:
    return str(_file(path))


def _tree(path: Path) -> str:
    return hashlib.sha256(_manifest(path, include_root_manifest=True)).hexdigest()


def _identity(native: dict[str, object]) -> dict[str, object]:
    return {name: native[name] for name in ("run_id", "job_id", "step_number", "node_count", "task_id")}


def _require_bytes(path: Path, payload: bytes, field: str, *, create: bool) -> None:
    if create:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _write(path, payload)
    elif _read(path) != payload:
        raise ValueError(f"derived {field} disagrees with source replay")


def derive_channels(native: dict[str, object], source: Path, output: Path,
                    *, create: bool) -> dict[str, object]:
    """Replay exact node/rank channel coverage and bind original capture manifests."""
    nodes = native.get("nodes")
    if not isinstance(nodes, list) or len(nodes) != native.get("node_count") or not nodes:
        raise ValueError("native canonicalization topology is invalid")
    reports = []
    expected_nodes = set()
    for node in nodes:
        name, local_ids = node["node_name"], node["local_task_ids"]
        if (not isinstance(name, str) or not name or name in expected_nodes
                or not isinstance(local_ids, list) or not local_ids
                or local_ids != list(range(len(local_ids)))
                or any(type(value) is not int for value in local_ids)):
            raise ValueError("native canonicalization rank coverage is invalid")
        expected_nodes.add(name)
        streams = source / "nodes" / name / "streams"
        paths = [("process-lifecycle", None), ("filesystem", None)]
        network = streams / "network-service"
        expected_ranks = {f"rank-{value}" for value in local_ids}
        if {path.name for path in network.iterdir()} != expected_ranks:
            raise ValueError("native network rank coverage is incomplete")
        paths.extend(("network-service", value) for value in local_ids)
        for channel, local_id in paths:
            relative = Path(channel) if local_id is None else Path(channel) / f"rank-{local_id}"
            channel_source = streams / relative
            destination = output / "nodes" / name / relative
            materialize, verify = _channel_functions(channel)
            if create:
                destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                materialize(channel_source, destination)
            result = verify(destination)
            if (result.run_id != native["run_id"]
                    or _digest(destination / "native-capture-manifest.json")
                    != _digest(channel_source / "manifest.json")):
                raise ValueError("canonical native capture manifest or run disagrees")
            reports.append(_channel_result(name, channel, result, local_task_id=local_id))
        if not create and {p.name for p in (output / "nodes" / name).iterdir()} != {
            "process-lifecycle", "filesystem", "network-service"
        }:
            raise ValueError("canonical channel inventory disagrees")
        if {p.name for p in (output / "nodes" / name / "network-service").iterdir()} != expected_ranks:
            raise ValueError("canonical network rank coverage disagrees")
    if {p.name for p in (output / "nodes").iterdir()} != expected_nodes:
        raise ValueError("canonical node inventory disagrees")
    return {"schema_version": "ambit.native-step-canonical-streams/v0.1",
            "status": "native-streams-canonicalized-binding-pending", **_identity(native),
            "task_identity_count": native.get("task_identity_count"),
            "channels": reports, "verification": "pass"}


def derive_rank_evidence(native: dict[str, object], source: Path, canonical: Path,
                         output: Path, *, create: bool) -> dict[str, object]:
    """Independently join every declared rank to one observed process lifetime."""
    nodes = []
    for node in native["nodes"]:
        name = node["node_name"]
        ancestry, projection, report = _derive_node(
            run_id=str(native["run_id"]), job_id=int(native["job_id"]),
            step_number=int(native["step_number"]), node_name=name,
            local_task_ids=tuple(node["local_task_ids"]), native_import=source,
            canonicalization=canonical,
        )
        _require_bytes(output / "nodes" / name / "task-ancestry.json", ancestry,
                       "rank ancestry", create=create)
        _require_bytes(output / "nodes" / name / "task-process-projection.json", projection,
                       "rank projection", create=create)
        nodes.append(report)
    index = {"schema_version": "ambit.native-step-rank-evidence/v0.1",
             "status": "native-rank-processes-bound-applicability-pending", **_identity(native),
             "rank_count": sum(int(node["rank_count"]) for node in nodes),
             "nodes": nodes, "verification": "pass"}
    if index["rank_count"] != native["task_identity_count"]:
        raise ValueError("derived rank accounting disagrees")
    evidence = decode_native_identity_evidence_set(_native_identity_evidence(index))
    # Artifact identities must remain distinct across steps of the same run.
    artifact = f"native-step-rank-binding:{native['run_id']}:{native['job_id']}:{native['step_number']}"
    payload = encode_native_identity_evidence_set(tuple(replace(value, source_artifact_id=artifact)
                                                        for value in evidence))
    _require_bytes(output / "native-identity-evidence.json", payload, "rank identity evidence", create=create)
    return index


def _context(source: Path, root: Path, *, create: bool) -> NativeStepDerivationContext:
    native = verify_native_step_import(source)
    canonical = derive_channels(native, source, root / "canonical", create=create)
    ranks = derive_rank_evidence(native, source, root / "canonical", root / "ranks", create=create)
    return NativeStepDerivationContext(source, root / "canonical", root / "ranks", native, canonical, ranks)


def _derive(context: NativeStepDerivationContext, root: Path, *, create: bool) -> dict[str, object]:
    execution, observations = derive_execution(
        context.native_import, context.canonicalization, context.rank_process_binding,
        None, None, _context=context,
    )
    _require_bytes(root / "execution-observations.jsonl", encode_authority_observations(observations),
                   "execution observations", create=create)
    with tempfile.TemporaryDirectory(prefix="ambit-native-step-replay-") as scratch:
        spool = _AuthorityObservationSpool(Path(scratch) / "observations.sqlite3")
        try:
            operation_root = root / "normalized-operations" if create else Path(scratch) / "normalized-operations"
            resources, values = derive_resources(
                context.canonicalization, context.rank_process_binding,
                observation_spool=spool, operation_root=operation_root, _context=context,
            )
            if values is not None:
                raise ValueError("native resource spool disagrees")
            if create:
                spool.write(root / "resource-observations.jsonl")
            elif (not spool.matches(root / "resource-observations.jsonl")
                  or _tree(operation_root) != _tree(root / "normalized-operations")):
                raise ValueError("resource observations or normalized operations disagree")
        finally:
            spool.close()
    return {"schema_version": SCHEMA, **_identity(context.native),
            "native_run_plan_sha256": context.native["native_run_plan_sha256"],
            "native_run_binding_sha256": context.native["native_run_binding_sha256"],
            "task_identity_count": context.native["task_identity_count"],
            "canonical": context.canonical, "ranks": context.ranks,
            "execution": execution, "resources": resources,
            "observation_count": execution["observation_count"] + resources["observation_count"],
            "coverage": "worker-step-observations-only", "full_workflow_qualified": False,
            "controller_scheduler_evidence": "separate-source-required",
            "workflow_state": "independent-host-timelines-required",
            "resource_policy": "binding-and-resolution-required", "verification": "pass"}


def create_native_step_derivation(*, source: Path, source_manifest_sha256: str,
                                  destination: Path, runtime_sha256: str) -> dict[str, object]:
    """Materialize a private child package; a manifest marks completed replay."""
    if (not destination.is_absolute() or destination.exists() or destination.is_symlink()
            or not source.is_absolute() or source.is_symlink()
            or re.fullmatch(r"[0-9a-f]{64}", runtime_sha256) is None
            or _digest(source / "SHA256SUMS") != source_manifest_sha256):
        raise ValueError("native step derivation source or destination disagrees")
    destination.mkdir(mode=0o700)
    context = _context(source, destination, create=True)
    report = _derive(context, destination, create=True)
    _write(destination / "source-binding.json", _canonical({
        "schema_version": "ambit.native-step-derivation-source/v0.1",
        "native_import": str(source), "native_import_manifest_sha256": source_manifest_sha256,
        "runtime_sha256": runtime_sha256,
    }))
    _write(destination / "summary.json", _canonical(report))
    _write(destination / "SHA256SUMS", _manifest(destination))
    return report


def verify_native_step_derivation(directory: Path, *, runtime_sha256: str,
                                  expected_source: Path | None = None,
                                  expected_source_manifest_sha256: str | None = None) -> dict[str, object]:
    """Replay raw sources, channel coverage, exact rank joins and both observations."""
    if (not directory.is_absolute() or directory.is_symlink() or not directory.is_dir()
            or {p.name for p in directory.iterdir()} != _ROOT
            or _read(directory / "SHA256SUMS") != _manifest(directory)):
        raise ValueError("native step derivation boundary disagrees")
    binding_payload = _read(directory / "source-binding.json")
    binding = json.loads(binding_payload)
    if (_canonical(binding) != binding_payload
            or set(binding) != {"schema_version", "native_import", "native_import_manifest_sha256", "runtime_sha256"}
            or binding.get("schema_version") != "ambit.native-step-derivation-source/v0.1"
            or binding.get("runtime_sha256") != runtime_sha256):
        raise ValueError("native step runtime or source binding disagrees")
    source = Path(binding["native_import"])
    if (not source.is_absolute() or source.is_symlink()
            or re.fullmatch(r"[0-9a-f]{64}", runtime_sha256) is None
            or (expected_source is not None and source != expected_source)
            or (expected_source_manifest_sha256 is not None
                and binding["native_import_manifest_sha256"] != expected_source_manifest_sha256)
            or _digest(source / "SHA256SUMS") != binding["native_import_manifest_sha256"]):
        raise ValueError("native step source selector disagrees")
    report = _derive(_context(source, directory, create=False), directory, create=False)
    if (_read(directory / "summary.json") != _canonical(report)
            or _digest(source / "SHA256SUMS") != binding["native_import_manifest_sha256"]):
        raise ValueError("native step semantic replay disagrees")
    return report
