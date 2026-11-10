"""Adapt the admitted native-transfer importer to generic all-step custody.

New imports use a distinct generic schema and bind task identity from plan and
contract. The transfer codec is shared with named qualification adapters.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from .production_native_step_import import (
    GENERIC_SCHEMA, create_native_step_import, verify_native_step_import,
)
from .production_native_run_evidence import _file
from .production_native_run_registry import (
    decode_production_native_run_binding, decode_production_native_run_plan,
)


@dataclass(frozen=True)
class RegisteredNativeStepImportAdapter:
    source_root: Path
    compatibility_manifest: Path
    compatibility_sha256: str
    task_authority_contract: Path
    task_authority_contract_sha256: str
    trusted_uid: int = 0
    adapter_id: str = "registered-native-transfer-import"

    def create(self, *, plan_payload: bytes, binding_payload: bytes,
               destination: Path) -> dict[str, object]:
        plan = decode_production_native_run_plan(plan_payload)
        binding = decode_production_native_run_binding(binding_payload)
        if (plan.run_id != binding.run_id
                or plan.task_authority_contract_sha256 != self.task_authority_contract_sha256):
            raise ValueError("registered step contract or run disagrees")
        manifests = tuple(
            (node, str(_file(self.source_root / f"job_{binding.job_id}" /
                             f"step_{binding.step_number}" / "node-packages" / node / "transfer-manifest.json")))
            for node in sorted(binding.allocated_nodes)
        )
        with tempfile.TemporaryDirectory(prefix=".native-step-controls-", dir=destination.parent) as temporary:
            controls = Path(temporary)
            plan_path, binding_path = controls / "plan.json", controls / "binding.json"
            plan_path.write_bytes(plan_payload)
            binding_path.write_bytes(binding_payload)
            plan_path.chmod(0o400)
            binding_path.chmod(0o400)
            return create_native_step_import(
                destination=destination, source_root=self.source_root, run_id=binding.run_id,
                job_id=binding.job_id, step_number=binding.step_number,
                expected_node_manifests=manifests,
                compatibility_manifest=self.compatibility_manifest,
                expected_compatibility_sha256=self.compatibility_sha256,
                run_plan=plan_path, run_binding=binding_path,
                task_authority_contract=self.task_authority_contract,
                expected_task_authority_contract_sha256=self.task_authority_contract_sha256,
                trusted_uid=self.trusted_uid,
            )

    def verify(self, directory: Path) -> dict[str, object]:
        report = verify_native_step_import(directory)
        if (report.get("verification") != "pass"
                or report.get("schema_version") != GENERIC_SCHEMA
                or report.get("task_authority_contract_sha256") != self.task_authority_contract_sha256
                or report.get("compatibility_manifest_sha256") != self.compatibility_sha256):
            raise ValueError("native import adapter contract or compatibility disagrees")
        return report
