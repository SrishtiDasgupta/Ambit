from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from src.ambit.native_registered_step_derivation_adapter import RegisteredNativeStepDerivationAdapter
from src.ambit.production_native_run_evidence import _canonical, _manifest
from src.ambit.production_native_run_registry import (
    encode_production_native_run_plan, encode_production_native_run_binding,
)
from tests.ambit.test_production_native_run_registry import plan
from tests.ambit.test_production_native_step_coverage import binding


def test_derivation_adapter_anchors_child_manifest_and_exact_plan_and_binding(tmp_path: Path) -> None:
    root = tmp_path / "ingested"
    child = root / "steps/attempt-000001-step-000001"
    child.mkdir(parents=True)
    frozen, step = plan(run_id="independent-workflow"), binding(step=1)
    plan_payload, binding_payload = encode_production_native_run_plan(frozen), encode_production_native_run_binding(step)
    (child / "native-run-plan.json").write_bytes(plan_payload)
    (child / "native-run-binding.json").write_bytes(binding_payload)
    (child / "native-run-plan.json").chmod(0o400)
    (child / "native-run-binding.json").chmod(0o400)
    (child / "SHA256SUMS").write_bytes(_manifest(child))
    (child / "SHA256SUMS").chmod(0o400)
    (root / "summary.json").write_bytes(_canonical({
        "schema_version": "ambit.production-native-run-evidence/v0.2",
        "run_id": frozen.run_id, "adapter_id": "registered-native-transfer-import",
        "coverage": "all-registered-step-sources",
    }))
    (root / "summary.json").chmod(0o400)
    (root / "SHA256SUMS").write_bytes(_manifest(root))
    (root / "SHA256SUMS").chmod(0o400)
    digest = hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest()
    adapter = RegisteredNativeStepDerivationAdapter(root, digest, "a" * 64)
    assert adapter.coverage == "all-registered-step-derived"
    source, pin = adapter.source_for(step)
    assert source == child
    assert pin == hashlib.sha256((child / "SHA256SUMS").read_bytes()).hexdigest()
    adapter.require_controls(source, plan_payload, binding_payload)
    with pytest.raises(ValueError, match="plan or binding"):
        adapter.require_controls(source, plan_payload, encode_production_native_run_binding(binding(step=0)))
    (child / "SHA256SUMS").chmod(0o600)
    (child / "SHA256SUMS").write_bytes(b"substituted child manifest\n")
    with pytest.raises(ValueError, match="child manifest"):
        adapter.source_for(step)
