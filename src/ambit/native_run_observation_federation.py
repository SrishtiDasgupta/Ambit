"""Federate all independently derived steps with one shared run-level assembly."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .authority_observation_assembly_package import verify_authority_observation_assembly
from .authority_observation_stream_federation import (
    AuthorityStreamSource, federate_authority_streams, verify_authority_stream_federation,
)
from .production_native_run_evidence import NativeStepEvidenceAdapter, _read, verify_native_run_evidence
from .production_native_run_registry import ProductionNativeRunRegistry


def _pin(path: Path, expected: str) -> None:
    if hashlib.sha256(_read(path / "SHA256SUMS")).hexdigest() != expected:
        raise ValueError("native run federation source manifest disagrees")


def _member_pin(root: Path, name: str) -> str:
    matches = [line.split(b"  ", 1)[0].decode("ascii")
               for line in _read(root / "SHA256SUMS").splitlines()
               if line.endswith(b"  " + name.encode("ascii"))]
    if len(matches) != 1 or re.fullmatch(r"[0-9a-f]{64}", matches[0]) is None:
        raise ValueError("source manifest must pin the exact observation member")
    return matches[0]


def _sources(
    *, registry: ProductionNativeRunRegistry, derived_run: Path, derived_manifest_sha256: str,
    source_adapter: NativeStepEvidenceAdapter, shared_assembly: Path, shared_manifest_sha256: str,
    projector: Path, assembler: Path, run_id: str, runtime_sha256: str, max_workers: int,
) -> tuple[tuple[AuthorityStreamSource, ...], dict[str, object]]:
    _pin(derived_run, derived_manifest_sha256)
    _pin(shared_assembly, shared_manifest_sha256)
    derived = verify_native_run_evidence(destination=derived_run, registry=registry, adapter=source_adapter,
                                         runtime_sha256=runtime_sha256, max_workers=max_workers)
    if derived.get("coverage") != "all-registered-step-derived" or derived.get("run_id") != run_id:
        raise ValueError("all registered derived steps for the exact run are required")
    streams = []
    entries = derived["steps"]
    if not isinstance(entries, list) or not entries:
        raise ValueError("native run federation has no registered steps")
    for index, entry in enumerate(entries):
        name = entry["directory"]
        if not isinstance(name, str) or Path(name).name != name or name in {".", ".."}:
            raise ValueError("derived step directory selector is invalid")
        child = derived_run / "steps" / name
        report = entry["source_summary"]
        for member, count_key in (("execution", "execution"), ("resource", "resources")):
            path = child / f"{member}-observations.jsonl"
            streams.append(AuthorityStreamSource(
                f"step_{index}_{member}", path,
                _member_pin(derived_run, f"steps/{name}/{member}-observations.jsonl"),
                report[count_key]["observation_count"],
            ))
    # Replay once for the run, independent of the number of worker steps. The
    # assembly's normal verifier checks its bound projections and implementations.
    shared = verify_authority_observation_assembly(directory=shared_assembly,
                                                  projector_path=projector, assembler_path=assembler)
    if not shared.observations or any(value.run_id != run_id for value in shared.observations):
        raise ValueError("shared assembly must belong to the exact run")
    path = shared_assembly / "authority-observations.jsonl"
    streams.append(AuthorityStreamSource("shared_run", path,
                                         _member_pin(shared_assembly, "authority-observations.jsonl"),
                                         len(shared.observations)))
    _pin(derived_run, derived_manifest_sha256)
    _pin(shared_assembly, shared_manifest_sha256)
    return tuple(streams), {"registered_step_count": len(entries), "shared_source_count": 1,
                            "full_workflow_qualified": False,
                            "state_and_reachability_admission": "required",
                            "runtime_sha256": runtime_sha256,
                            "derived_run": str(derived_run), "shared_assembly": str(shared_assembly),
                            "derived_run_manifest_sha256": derived_manifest_sha256,
                            "shared_assembly_manifest_sha256": shared_manifest_sha256}


def federate_native_run_observations(
    *, registry: ProductionNativeRunRegistry, derived_run: Path, derived_manifest_sha256: str,
    source_adapter: NativeStepEvidenceAdapter, shared_assembly: Path, shared_manifest_sha256: str,
    projector: Path, assembler: Path, run_id: str, runtime_sha256: str, output: Path,
    max_workers: int = 2,
) -> dict[str, object]:
    """Replay all step sources once, then merge with global duplicate rejection."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    streams, coverage = _sources(
        registry=registry, derived_run=derived_run, derived_manifest_sha256=derived_manifest_sha256,
        source_adapter=source_adapter, shared_assembly=shared_assembly,
        shared_manifest_sha256=shared_manifest_sha256, projector=projector, assembler=assembler,
        run_id=run_id, runtime_sha256=runtime_sha256, max_workers=max_workers,
    )
    report = federate_authority_streams(sources=streams, run_id=run_id, output=output)
    return {**report, **coverage}


def verify_native_run_observations(
    *, registry: ProductionNativeRunRegistry, derived_run: Path, derived_manifest_sha256: str,
    source_adapter: NativeStepEvidenceAdapter, shared_assembly: Path, shared_manifest_sha256: str,
    projector: Path, assembler: Path, run_id: str, runtime_sha256: str, output: Path, output_sha256: str,
    max_workers: int = 2,
) -> dict[str, object]:
    """Reconstruct the merge from the exact replayed run and shared sources."""
    streams, coverage = _sources(
        registry=registry, derived_run=derived_run, derived_manifest_sha256=derived_manifest_sha256,
        source_adapter=source_adapter, shared_assembly=shared_assembly,
        shared_manifest_sha256=shared_manifest_sha256, projector=projector, assembler=assembler,
        run_id=run_id, runtime_sha256=runtime_sha256, max_workers=max_workers,
    )
    report = verify_authority_stream_federation(sources=streams, run_id=run_id,
                                               output=output, output_sha256=output_sha256)
    return {**report, **coverage}
