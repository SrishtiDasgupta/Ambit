from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

import src.ambit.native_registered_step_import_adapter as module
from src.ambit.production_native_run_registry import (
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
    decode_production_native_run_plan,
    encode_production_native_run_plan, encode_production_native_run_binding,
)
from tests.ambit.test_production_native_run_registry import plan
from tests.ambit.test_production_native_step_coverage import binding


def test_adapter_uses_exact_registry_step_and_contract_without_workload_name_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    frozen = replace(plan(run_id="independent-workflow"), task_id="task:dataset-analysis",
                     schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V03,
                     task_authority_contract_sha256="a" * 64)
    registered = binding(step=1)
    for node in registered.allocated_nodes:
        root = tmp_path / "native" / "job_700" / "step_1" / "node-packages" / node
        root.mkdir(parents=True)
        (root / "transfer-manifest.json").write_bytes(b"{}\n")
        (root / "transfer-manifest.json").chmod(0o400)
    expected_plan = encode_production_native_run_plan(frozen)
    expected_binding = encode_production_native_run_binding(registered)
    report = {"schema_version": module.GENERIC_SCHEMA,
              "verification": "pass", "task_authority_contract_sha256": "a" * 64,
              "compatibility_manifest_sha256": "b" * 64}
    calls = []
    def create(**kwargs):
        calls.append(kwargs)
        assert kwargs["run_id"] == frozen.run_id
        assert kwargs["job_id"] == 700 and kwargs["step_number"] == 1
        assert "_generic_import" not in kwargs
        assert kwargs["run_plan"].read_bytes() == expected_plan
        assert kwargs["run_binding"].read_bytes() == expected_binding
        assert tuple(item[0] for item in kwargs["expected_node_manifests"]) == tuple(sorted(registered.allocated_nodes))
        kwargs["destination"].mkdir()
        return report
    monkeypatch.setattr(module, "create_native_step_import", create)
    monkeypatch.setattr(module, "verify_native_step_import", lambda path: report)
    adapter = module.RegisteredNativeStepImportAdapter(
        tmp_path / "native", tmp_path / "compatibility.json", "b" * 64,
        tmp_path / "contract.json", "a" * 64,
    )
    destination = tmp_path / "step-import"
    assert adapter.create(plan_payload=expected_plan, binding_payload=expected_binding,
                          destination=destination) == report
    assert adapter.verify(destination) == report
    assert len(calls) == 1
    assert not list(tmp_path.glob(".native-step-controls-*"))
    monkeypatch.setattr(module, "verify_native_step_import",
                        lambda path: {**report, "task_authority_contract_sha256": "c" * 64})
    with pytest.raises(ValueError, match="contract or compatibility"):
        adapter.verify(destination)


@pytest.mark.parametrize("task_id,argv", [
    ("task:dataset-report", ("/usr/bin/data-report", "--input", "/data/input.csv")),
    ("task:checkpoint-analysis", ("/opt/tools/checkpoint-inspect", "/work/checkpoint")),
])
@pytest.mark.parametrize("topology_envelope", [False, True])
def test_real_import_verifier_accepts_generic_preregistered_workloads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, task_id: str, argv: tuple[str, ...],
    topology_envelope: bool,
) -> None:
    from src.ambit.storage.json_task_authority import (
        decode_task_authority_contract, encode_task_authority_contract,
    )
    from tests.ambit import test_lammps_native_evidence_import as fixtures
    digest = hashlib.sha256((json.dumps(list(argv), separators=(",", ":")) + "\n").encode()).hexdigest()
    monkeypatch.setattr(fixtures, "WORKLOAD_ARGV", argv)
    monkeypatch.setattr(fixtures, "WORKLOAD_ARGV_SHA256", digest)
    source, _ = fixtures._source(tmp_path, rank_network=True, snapshots=True, invocations=True)
    compatibility = fixtures._compatibility(tmp_path)
    plan_path, binding_path, contract_path, _ = fixtures._preregistration(
        tmp_path, plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    )
    contract_payload = encode_task_authority_contract(replace(
        decode_task_authority_contract(contract_path.read_bytes()), task_id=task_id,
    ))
    contract_digest = hashlib.sha256(contract_payload).hexdigest()
    contract_path.chmod(0o600)
    contract_path.write_bytes(contract_payload)
    contract_path.chmod(0o400)
    frozen = replace(decode_production_native_run_plan(plan_path.read_bytes()),
                     task_id=task_id, task_authority_contract_sha256=contract_digest)
    if topology_envelope:
        frozen = replace(frozen, schema_version=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V07,
            attempts=(replace(frozen.attempts[0], nodes=4, mpi_ranks=8, memory_mib=2048),),
            workload_command_argv_sha256=None, workload_command_argv_sha256s=(digest,),
            apptainer_executable_sha256=None, apptainer_executable_sha256s=("d" * 64,))
    adapter = module.RegisteredNativeStepImportAdapter(
        source_root=source, compatibility_manifest=compatibility,
        compatibility_sha256=hashlib.sha256(compatibility.read_bytes()).hexdigest(),
        task_authority_contract=contract_path, task_authority_contract_sha256=contract_digest,
        trusted_uid=source.stat().st_uid,
    )
    destination = tmp_path / "generic-step-import"
    created = adapter.create(plan_payload=encode_production_native_run_plan(frozen),
                             binding_payload=binding_path.read_bytes(), destination=destination)
    assert created == adapter.verify(destination)
    assert created["schema_version"] == "ambit.production-native-step-import/v0.1"
    assert created["task_id"] == task_id
    if topology_envelope:
        assert created["workload_invocation"]["workload_command_argv_sha256s"] == [digest]
    else:
        assert created["workload_invocation"]["workload_command_argv_sha256"] == digest
    assert created["node_count"] == 2
    assert created["invocation_observation_count"] == 4
    from src.ambit.lammps_native_evidence_import import (
        LammpsNativeEvidenceImportError, verify_lammps_native_evidence_import,
    )
    with pytest.raises(LammpsNativeEvidenceImportError, match="named qualification"):
        verify_lammps_native_evidence_import(destination)
    if topology_envelope:
        from src.ambit.production_native_step_import import NativeStepImportError
        # Even a consistently resealed derived package must replay plan membership.
        reduced = replace(frozen, attempts=(replace(frozen.attempts[0], nodes=2, mpi_ranks=2),))
        changed_plan = encode_production_native_run_plan(reduced)
        retained_plan = destination / "native-run-plan.json"
        retained_plan.chmod(0o600)
        retained_plan.write_bytes(changed_plan)
        retained_plan.chmod(0o400)
        index_path = destination / "native-evidence-index.json"
        index = json.loads(index_path.read_bytes())
        index["native_run_plan_sha256"] = hashlib.sha256(changed_plan).hexdigest()
        index_path.chmod(0o600)
        index_path.write_bytes(fixtures._canonical(index))
        index_path.chmod(0o400)
        manifest = destination / "SHA256SUMS"
        manifest.chmod(0o600)
        manifest.write_text("".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(destination).as_posix()}\n"
            for path in sorted(destination.rglob("*")) if path.is_file() and path != manifest
        ))
        manifest.chmod(0o400)
        with pytest.raises(NativeStepImportError, match="preregistration disagrees"):
            adapter.verify(destination)
        with pytest.raises(NativeStepImportError, match="preregistration disagrees"):
            adapter.create(plan_payload=changed_plan, binding_payload=binding_path.read_bytes(),
                           destination=tmp_path / "out-of-envelope")
        assert not (tmp_path / "out-of-envelope").exists()


def test_generic_import_cannot_downgrade_missing_live_invocation_evidence(tmp_path: Path) -> None:
    from tests.ambit import test_lammps_native_evidence_import as fixtures
    from src.ambit.production_native_step_import import NativeStepImportError
    source, _ = fixtures._source(tmp_path, rank_network=True, snapshots=True, invocations=False)
    compatibility = fixtures._compatibility(tmp_path)
    plan_path, binding_path, contract_path, contract_digest = fixtures._preregistration(
        tmp_path, plan_schema=PRODUCTION_NATIVE_RUN_PLAN_SCHEMA_V04,
    )
    adapter = module.RegisteredNativeStepImportAdapter(
        source_root=source, compatibility_manifest=compatibility,
        compatibility_sha256=hashlib.sha256(compatibility.read_bytes()).hexdigest(),
        task_authority_contract=contract_path, task_authority_contract_sha256=contract_digest,
        trusted_uid=source.stat().st_uid,
    )
    destination = tmp_path / "incomplete-step"
    with pytest.raises(NativeStepImportError, match="requires preregistered invocation evidence"):
        adapter.create(plan_payload=plan_path.read_bytes(), binding_payload=binding_path.read_bytes(),
                       destination=destination)
    assert not destination.exists()
