from __future__ import annotations

import json
import hashlib
from dataclasses import dataclass, replace
from pathlib import Path
from typing import ClassVar

import pytest

from src.ambit.production_native_run_evidence import (
    NativeRunEvidenceError, create_native_run_evidence, verify_native_run_evidence,
)
from src.ambit.production_native_run_registry import encode_production_native_run_binding
from tests.ambit.test_production_native_run_registry import plan, registry
from tests.ambit.test_production_native_step_coverage import binding


@dataclass(frozen=True)
class FixtureAdapter:
    adapter_id: str = "fixture-native-step"
    fail_step: int = -1

    def create(self, *, plan_payload: bytes, binding_payload: bytes, destination: Path) -> dict[str, object]:
        value = json.loads(binding_payload)
        if value["step_number"] == self.fail_step:
            raise ValueError("deliberate failed step")
        destination.mkdir()
        (destination / "binding.json").write_bytes(binding_payload)
        (destination / "binding.json").chmod(0o400)
        (destination / "plan.json").write_bytes(plan_payload)
        (destination / "plan.json").chmod(0o400)
        return self.verify(destination)

    def verify(self, directory: Path) -> dict[str, object]:
        if {p.name for p in directory.iterdir()} != {"binding.json", "plan.json"}:
            raise ValueError("unexpected step members")
        value = json.loads((directory / "binding.json").read_bytes())
        return {"run_id": value["run_id"], "job_id": value["job_id"],
                "step_number": value["step_number"], "verification": "pass",
                "node_count": len(value["allocated_nodes"]),
                "task_identity_count": value["expected_task_count"],
                "native_run_plan_sha256": hashlib.sha256((directory / "plan.json").read_bytes()).hexdigest(),
                "native_run_binding_sha256": hashlib.sha256((directory / "binding.json").read_bytes()).hexdigest()}


@dataclass(frozen=True)
class CountingAdapter(FixtureAdapter):
    replay_calls: ClassVar[list[str]] = []

    def verify(self, directory: Path) -> dict[str, object]:
        self.replay_calls.append(directory.name)
        return super().verify(directory)


@dataclass(frozen=True)
class MutatingReplayAdapter(FixtureAdapter):
    def create(self, *, plan_payload: bytes, binding_payload: bytes, destination: Path) -> dict[str, object]:
        destination.mkdir()
        for name, payload in (("plan.json", plan_payload), ("binding.json", binding_payload)):
            (destination / name).write_bytes(payload)
            (destination / name).chmod(0o400)
        return FixtureAdapter.verify(self, destination)

    def verify(self, directory: Path) -> dict[str, object]:
        report = FixtureAdapter.verify(self, directory)
        path = directory / "plan.json"
        path.chmod(0o600)
        path.write_bytes(path.read_bytes() + b"\n")
        return report


def setup_registry(root: Path, *, task_id: str = "task:independent-workflow"):
    store = registry(root)
    frozen = replace(plan(run_id="independent-workflow"), task_id=task_id)
    store.register(frozen)
    for step in (0, 1):
        value = binding(step=step)
        store.bind(run_id=value.run_id, attempt_ordinal=1, cluster_name=value.cluster_name,
                   job_id=value.job_id, step_number=step, execution_uid=value.execution_uid,
                   allocated_nodes=value.allocated_nodes, expected_task_count=value.expected_task_count,
                   observed_at_utc=frozen.created_at_utc)
    return store, frozen


@pytest.mark.parametrize("task_id", ["task:dataset-analysis", "task:simulation-restart"])
def test_imports_every_registered_step_and_independently_replays(tmp_path: Path, task_id: str) -> None:
    store, frozen = setup_registry(tmp_path, task_id=task_id)
    destination = tmp_path / "run-evidence"
    result = create_native_run_evidence(registry=store, run_id=frozen.run_id,
                                        destination=destination, adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=2)
    assert result["step_count"] == 2
    assert [item["step_number"] for item in result["steps"]] == [0, 1]
    assert result["task_id"] == task_id
    assert result["coverage"] == "all-registered-step-sources"
    assert result["full_workflow_qualified"] is False
    assert result["controller_scheduler_evidence"] == "separate-source-required"
    assert verify_native_run_evidence(destination=destination, registry=store, adapter=FixtureAdapter(),
                                      runtime_sha256="a" * 64, max_workers=2) == result


def test_failed_second_step_retains_partial_and_never_publishes_a_successful_subset(tmp_path: Path) -> None:
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    with pytest.raises(NativeRunEvidenceError):
        create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                   adapter=FixtureAdapter(fail_step=1), runtime_sha256="a" * 64, max_workers=2)
    assert not destination.exists()
    assert destination.with_name(destination.name + ".partial").is_dir()
    failure = json.loads((destination.with_name(destination.name + ".partial") / "failure.json").read_bytes())
    assert failure["phase"] == "step-source-materialization"


def test_replay_rejects_removed_step_even_when_outer_manifest_is_resealed(tmp_path: Path) -> None:
    import src.ambit.production_native_run_evidence as module
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                               adapter=FixtureAdapter(), runtime_sha256="a" * 64)
    # Simulate a manifest-consistent substitution of the step evidence.
    path = destination / "steps" / "attempt-000001-step-000001" / "binding.json"
    path.chmod(0o600)
    path.write_bytes(encode_production_native_run_binding(binding(step=0)))
    (destination / "SHA256SUMS").chmod(0o600)
    (destination / "SHA256SUMS").write_bytes(module._manifest(destination))
    with pytest.raises(NativeRunEvidenceError):
        verify_native_run_evidence(destination=destination, registry=store, adapter=FixtureAdapter(), runtime_sha256="a" * 64)


def test_existing_destination_is_preserved_and_worker_limit_is_validated(tmp_path: Path) -> None:
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                   adapter=FixtureAdapter(), runtime_sha256="a" * 64)
    assert list(destination.iterdir()) == []
    with pytest.raises(NativeRunEvidenceError, match="worker"):
        create_native_run_evidence(registry=store, run_id=frozen.run_id,
                                   destination=tmp_path / "another", adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=0)


def test_registry_anchor_rejects_a_resealed_subset_with_a_consistent_summary(tmp_path: Path) -> None:
    import src.ambit.production_native_run_evidence as module
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    report = create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                        adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=1)
    step = destination / "steps" / "attempt-000001-step-000001"
    (step / "binding.json").unlink()
    (step / "plan.json").unlink()
    step.rmdir()
    (destination / "bindings" / "attempt-000001-step-000001.json").unlink()
    summary = destination / "summary.json"
    summary.chmod(0o600)
    summary.write_bytes(module._canonical({**report, "step_count": 1, "steps": report["steps"][:1]}))
    (destination / "SHA256SUMS").chmod(0o600)
    (destination / "SHA256SUMS").write_bytes(module._manifest(destination))
    with pytest.raises(NativeRunEvidenceError, match="trusted registry"):
        verify_native_run_evidence(destination=destination, registry=store, adapter=FixtureAdapter(), runtime_sha256="a" * 64)


def test_child_binding_cannot_be_substituted_with_consistent_counts_and_resealed_manifests(tmp_path: Path) -> None:
    import src.ambit.production_native_run_evidence as module
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    report = create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                        adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=1)
    child = destination / "steps" / "attempt-000001-step-000000"
    path = child / "binding.json"
    path.chmod(0o600)
    path.write_bytes(encode_production_native_run_binding(replace(binding(), execution_uid=123)))
    report["steps"][0]["source_summary"] = FixtureAdapter().verify(child)
    report["steps"][0]["step_tree_sha256"] = hashlib.sha256(module._manifest(child, include_root_manifest=True)).hexdigest()
    (destination / "summary.json").chmod(0o600)
    (destination / "summary.json").write_bytes(module._canonical(report))
    (destination / "SHA256SUMS").chmod(0o600)
    (destination / "SHA256SUMS").write_bytes(module._manifest(destination))
    with pytest.raises(NativeRunEvidenceError, match="step.*replay failed"):
        verify_native_run_evidence(destination=destination, registry=store, adapter=FixtureAdapter(),
                                   runtime_sha256="a" * 64, max_workers=1)


def test_runtime_substitution_and_interrupted_publication_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import src.ambit.production_native_run_evidence as module
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "run-evidence"
    create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                               adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=1)
    with pytest.raises(NativeRunEvidenceError, match="summary disagrees"):
        verify_native_run_evidence(destination=destination, registry=store, adapter=FixtureAdapter(),
                                   runtime_sha256="b" * 64, max_workers=1)

    def interrupt_manifest_publication(*args, **kwargs):
        raise OSError("simulated publication interruption")

    monkeypatch.setattr(module.os, "link", interrupt_manifest_publication)
    interrupted = tmp_path / "interrupted"
    with pytest.raises(OSError, match="publication interruption"):
        create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=interrupted,
                                   adapter=FixtureAdapter(), runtime_sha256="a" * 64, max_workers=1)
    assert interrupted.is_dir()
    assert not (interrupted / "SHA256SUMS").exists()
    with pytest.raises(NativeRunEvidenceError, match="boundary"):
        verify_native_run_evidence(destination=interrupted, registry=store, adapter=FixtureAdapter(),
                                   runtime_sha256="a" * 64, max_workers=1)


def test_creation_reuses_only_byte_bound_replay_within_the_same_transaction(tmp_path: Path) -> None:
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "evidence"
    CountingAdapter.replay_calls.clear()
    result = create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                        adapter=CountingAdapter(), runtime_sha256="a" * 64, max_workers=1)
    # One constructor check plus one independent replay per step. Sealing must
    # not normalize every event again after those verified bytes are pinned.
    assert len(CountingAdapter.replay_calls) == 4
    assert verify_native_run_evidence(registry=store, destination=destination, adapter=CountingAdapter(),
                                      runtime_sha256="a" * 64, max_workers=1) == result
    assert len(CountingAdapter.replay_calls) == 6


def test_replay_reuse_rejects_bytes_changed_during_semantic_replay(tmp_path: Path) -> None:
    store, frozen = setup_registry(tmp_path)
    destination = tmp_path / "evidence"
    with pytest.raises(NativeRunEvidenceError, match="changed during semantic replay"):
        create_native_run_evidence(registry=store, run_id=frozen.run_id, destination=destination,
                                   adapter=MutatingReplayAdapter(), runtime_sha256="a" * 64, max_workers=1)
    assert not destination.exists()
