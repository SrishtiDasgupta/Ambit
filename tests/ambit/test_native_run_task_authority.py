from __future__ import annotations

from types import SimpleNamespace

import pytest

from src.ambit.native_run_task_authority import RegisteredNativeRunAuthoritySourceAdapter
from tests.ambit.test_production_native_run_registry import plan


def adapter(root):
    return RegisteredNativeRunAuthoritySourceAdapter(registry_root=root / "registry", source_run=root / "source",
        source_manifest_sha256="a" * 64, derived_run=root / "derived", derived_manifest_sha256="b" * 64,
        shared_assembly=root / "shared", shared_manifest_sha256="c" * 64,
        projector=root / "projector.py", assembler=root / "assembler.py", runtime_sha256="d" * 64)


def test_native_bridge_requires_frozen_contract_before_replaying_steps(tmp_path, monkeypatch):
    import src.ambit.native_run_task_authority as module
    frozen = plan()
    monkeypatch.setattr(module, "ProductionNativeRunRegistry", lambda **kwargs: SimpleNamespace(load=lambda run_id: frozen))
    calls = []
    monkeypatch.setattr(module, "_sources", lambda **kwargs: calls.append(kwargs))
    with pytest.raises(ValueError, match="frozen"):
        adapter(tmp_path).replay(run_id=frozen.run_id, task_id="task:substituted", contract_sha256=frozen.task_contract_sha256)
    with pytest.raises(ValueError, match="frozen"):
        adapter(tmp_path).replay(run_id=frozen.run_id, task_id=frozen.task_id, contract_sha256="0" * 64)
    assert calls == []


def test_native_bridge_reuses_all_step_replay_and_one_shared_assembly(tmp_path, monkeypatch):
    import src.ambit.native_run_task_authority as module
    frozen = plan()
    monkeypatch.setattr(module, "ProductionNativeRunRegistry", lambda **kwargs: SimpleNamespace(load=lambda run_id: frozen))
    calls = []
    streams = (SimpleNamespace(label="fixture"),)
    def replay(**kwargs):
        calls.append(kwargs)
        return streams, {"registered_step_count": 2, "shared_source_count": 1, "full_workflow_qualified": False}
    monkeypatch.setattr(module, "_sources", replay)
    result = adapter(tmp_path).replay(run_id=frozen.run_id, task_id=frozen.task_id, contract_sha256=frozen.task_contract_sha256)
    assert result.streams == streams
    assert result.run_id == frozen.run_id
    assert len(calls) == 1
    assert calls[0]["max_workers"] == 2
    assert calls[0]["derived_run"] == tmp_path / "derived"
    assert calls[0]["shared_assembly"] == tmp_path / "shared"
    assert calls[0]["source_adapter"].source_run == tmp_path / "source"
    assert result.provenance["shared_source_count"] == 1
