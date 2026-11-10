from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.native_run_observation_federation as module
from src.ambit.production_native_run_evidence import _manifest
from src.ambit.authority_observation_stream_federation import AuthorityStreamFederationError
from src.ambit.storage.json_task_authority import encode_authority_observations
from tests.ambit.test_task_authority import observation


@pytest.mark.parametrize("duplicate_shared", [False, True])
def test_all_steps_and_one_shared_source_are_replayed_and_federated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, duplicate_shared: bool,
) -> None:
    root, shared = tmp_path / "derived", tmp_path / "shared"
    root.mkdir()
    shared.mkdir()
    values = tuple(observation(index, initiator=None if index == 2 else "process:worker-1")
                   for index in range(1, 6))
    entries = []
    for index in (0, 1):
        name = f"attempt-000001-step-{index:06d}"
        child = root / "steps" / name
        child.mkdir(parents=True)
        for kind, value in (("execution", values[index * 2]), ("resource", values[index * 2 + 1])):
            (child / f"{kind}-observations.jsonl").write_bytes(encode_authority_observations((value,)))
            (child / f"{kind}-observations.jsonl").chmod(0o400)
        entries.append({"directory": name, "source_summary": {
            "execution": {"observation_count": 1}, "resources": {"observation_count": 1}}})
    replay = {"run_id": values[0].run_id, "coverage": "all-registered-step-derived", "steps": entries}
    calls = []
    def verify_derived(**kwargs):
        calls.append("all-steps")
        return replay
    def verify_shared(**kwargs):
        calls.append("shared")
        value = values[0] if duplicate_shared else values[4]
        return SimpleNamespace(observations=(value,))
    monkeypatch.setattr(module, "verify_native_run_evidence", verify_derived)
    monkeypatch.setattr(module, "verify_authority_observation_assembly", verify_shared)
    payload = encode_authority_observations((values[0] if duplicate_shared else values[4],))
    (shared / "authority-observations.jsonl").write_bytes(payload)
    (shared / "authority-observations.jsonl").chmod(0o400)
    (root / "SHA256SUMS").write_bytes(_manifest(root))
    (shared / "SHA256SUMS").write_bytes(_manifest(shared))
    (root / "SHA256SUMS").chmod(0o400)
    (shared / "SHA256SUMS").chmod(0o400)
    common = dict(
        registry=object(), derived_run=root,
        derived_manifest_sha256=hashlib.sha256((root / "SHA256SUMS").read_bytes()).hexdigest(),
        source_adapter=object(), shared_assembly=shared,
        shared_manifest_sha256=hashlib.sha256((shared / "SHA256SUMS").read_bytes()).hexdigest(),
        projector=tmp_path / "projector.py", assembler=tmp_path / "assembler.py",
        run_id=values[0].run_id, runtime_sha256="a" * 64,
    )
    output = tmp_path / "observations.jsonl"
    if duplicate_shared:
        with pytest.raises(AuthorityStreamFederationError):
            module.federate_native_run_observations(output=output, **common)
        assert not output.exists()
    else:
        report = module.federate_native_run_observations(output=output, **common)
        assert report["observation_count"] == 5
        assert report["registered_step_count"] == 2
        assert report["shared_source_count"] == 1
        assert report["full_workflow_qualified"] is False
        assert report["unresolved_identity_count"] == 1
        assert output.read_bytes() == encode_authority_observations(values)
        assert module.verify_native_run_observations(
            output=output, output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(), **common,
        ) == report
    assert calls.count("all-steps") == calls.count("shared")
    assert calls[:2] == ["all-steps", "shared"]
