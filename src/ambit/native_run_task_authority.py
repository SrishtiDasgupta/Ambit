"""Whole native-run source adapter for workload-neutral streaming evaluation."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .native_registered_step_derivation_adapter import RegisteredNativeStepDerivationAdapter
from .native_run_observation_federation import _sources
from .production_native_run_registry import ProductionNativeRunRegistry
from .task_authority_stream_package import ReplayedTaskAuthoritySources


@dataclass(frozen=True)
class RegisteredNativeRunAuthoritySourceAdapter:
    registry_root: Path
    source_run: Path
    source_manifest_sha256: str
    derived_run: Path
    derived_manifest_sha256: str
    shared_assembly: Path
    shared_manifest_sha256: str
    projector: Path
    assembler: Path
    runtime_sha256: str
    max_workers: int = 2
    adapter_id: str = "registered-native-run-authority"

    def replay(self, *, run_id: str, task_id: str, contract_sha256: str) -> ReplayedTaskAuthoritySources:
        """Replay every registered step and shared source, with no bulk merge copy."""
        registry = ProductionNativeRunRegistry(root=self.registry_root, trusted_uid=os.geteuid(), read_only=True)
        frozen = registry.load(run_id)
        if frozen.run_id != run_id or frozen.task_id != task_id or frozen.task_contract_sha256 != contract_sha256:
            raise ValueError("evaluation task or contract disagrees with the frozen native run plan")
        step_adapter = RegisteredNativeStepDerivationAdapter(self.source_run, self.source_manifest_sha256,
                                                             self.runtime_sha256)
        streams, receipt = _sources(registry=registry, derived_run=self.derived_run,
            derived_manifest_sha256=self.derived_manifest_sha256, source_adapter=step_adapter,
            shared_assembly=self.shared_assembly, shared_manifest_sha256=self.shared_manifest_sha256,
            projector=self.projector, assembler=self.assembler, run_id=run_id,
            runtime_sha256=self.runtime_sha256, max_workers=self.max_workers)
        return ReplayedTaskAuthoritySources(run_id, task_id, contract_sha256, streams, {
            **receipt, "source_run": str(self.source_run), "source_manifest_sha256": self.source_manifest_sha256})
