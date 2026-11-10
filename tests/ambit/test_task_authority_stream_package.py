from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_stream_federation import AuthorityStreamSource
from src.ambit.dynamic_authority_binding_package import create_dynamic_authority_binding_package
from src.ambit.schemas.authority_resource_policy import AuthorityResourcePolicy
from src.ambit.schemas.dynamic_authority_bindings import (
    BindingResolutionPhase, BindingSourceKind, DynamicAuthorityBindingPlan,
    DynamicAuthorityBindingPlanEntry, TrustedBindingInputSet,
)
from src.ambit.storage.json_authority_resource_policy import encode_authority_resource_policy
from src.ambit.storage.json_dynamic_authority_bindings import encode_dynamic_authority_binding_plan, encode_trusted_binding_input_set
from src.ambit.storage.json_task_authority import encode_authority_observations, encode_task_authority_contract
from src.ambit.task_authority_stream_package import (
    DynamicBindingsPackageSource, ReplayedTaskAuthoritySources, WorkflowStatePackageSource,
    materialize_task_authority_stream_package, verify_task_authority_stream_package,
)
from src.ambit.workflow_state_package import materialize_workflow_state_package
from tests.ambit.test_task_authority import bindings, contract, observation, rule
from tests.ambit.test_workflow_state_package import _source
from tests.ambit.test_workflow_state_reconstruction import CLOCK, HOST, RUN_ID


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


@dataclass
class Adapter:
    path: Path
    calls: list[str]
    rejected: bool = False
    adapter_id: str = "fixture-authority-sources"

    def replay(self, *, run_id, task_id, contract_sha256):
        self.calls.append(run_id)
        if self.rejected:
            raise ValueError("upstream source semantic replay rejected")
        return ReplayedTaskAuthoritySources(run_id, task_id, contract_sha256,
            (AuthorityStreamSource("workers", self.path, sha(self.path.read_bytes()), 2),),
            {"coverage": "fixture-only", "source": str(self.path)})


def fixture(root):
    source, reconstructor = _source(root)
    state = root / "state"
    materialize_workflow_state_package(source_stream=source, expected_source_sha256=sha(source.read_bytes()),
        destination=state, run_id=RUN_ID, clock_domain_id=CLOCK, reconstructor_path=reconstructor)
    state_source = WorkflowStatePackageSource(state, sha((state / "SHA256SUMS").read_bytes()))
    observations = tuple(replace(observation(index), run_id=RUN_ID, source_host=HOST, clock_domain_id=CLOCK)
                         for index in (1, 2))
    stream = root / "observations.jsonl"
    stream.write_bytes(encode_authority_observations(observations))
    frozen = contract(rule(limit=1))
    contract_path = root / "contract.json"
    contract_path.write_bytes(encode_task_authority_contract(frozen))
    contract_sha = sha(contract_path.read_bytes())
    policy_path, plan_path, trusted_path = root / "policy.json", root / "binding-plan.json", root / "trusted-inputs.json"
    policy_path.write_bytes(encode_authority_resource_policy(AuthorityResourcePolicy("fixture-policy", frozen.task_id, contract_sha, (), ())))
    entries = tuple(DynamicAuthorityBindingPlanEntry(item.binding_name, True, BindingSourceKind.EXACT_IDENTITIES,
                    BindingResolutionPhase.PRE_RUN, item.canonical_identities, None, (), None) for item in bindings().values)
    plan_path.write_bytes(encode_dynamic_authority_binding_plan(DynamicAuthorityBindingPlan(
        "dynamic-authority-plan:fixture", frozen.task_id, contract_sha, "profile:fixture", entries)))
    trusted_path.write_bytes(encode_trusted_binding_input_set(TrustedBindingInputSet(RUN_ID, frozen.task_id, sha(plan_path.read_bytes()), contract_sha, ())))
    implementation = Path(__file__).resolve().parents[2] / "src/ambit/dynamic_authority_binding_package.py"
    bound = root / "dynamic-bindings"
    create_dynamic_authority_binding_package(binding_plan=plan_path, resource_policy=policy_path, task_contract=contract_path,
        trusted_inputs=trusted_path, runtime_implementation=implementation, destination=bound,
        binding_plan_sha256=sha(plan_path.read_bytes()), resource_policy_sha256=sha(policy_path.read_bytes()),
        task_contract_sha256=contract_sha, trusted_inputs_sha256=sha(trusted_path.read_bytes()), runtime_implementation_sha256=sha(implementation.read_bytes()))
    adapter = Adapter(stream, [])
    options = dict(adapter=adapter, run_id=RUN_ID, contract_path=contract_path,
        expected_contract_sha256=contract_sha,
        bindings_source=DynamicBindingsPackageSource(bound, sha((bound / "SHA256SUMS").read_bytes())), workflow_sources=(state_source,),
        reconstructor_path=reconstructor, runtime_sha256="a" * 64, scratch_root=root)
    return options, adapter


def test_package_replays_sources_and_reconstructs_every_derived_byte(tmp_path):
    options, adapter = fixture(tmp_path)
    output = tmp_path / "evaluation"
    created = materialize_task_authority_stream_package(destination=output, **options)
    verified = verify_task_authority_stream_package(directory=output, expected_manifest_sha256=created["manifest_sha256"],
        adapter=adapter, reconstructor_path=options["reconstructor_path"], runtime_sha256="a" * 64, scratch_root=tmp_path)
    assert created == verified
    assert adapter.calls == [RUN_ID, RUN_ID]
    assert created["classification_counts"]["required"] == 1
    assert created["classification_counts"]["outside-contract"] == 1
    assert created["source_admission"] == "upstream-semantic-replay"
    assert created["full_workflow_qualified"] is False
    assert created["reachability_coverage"] == "not-assessed"
    assert not (tmp_path / "evaluation.partial").exists()


@pytest.mark.parametrize("failure", ["upstream", "contract-pin", "bindings-pin", "bindings-resealed", "state-pin", "state-run"])
def test_source_failure_keeps_destination_unpublished(tmp_path, failure):
    options, adapter = fixture(tmp_path)
    if failure == "upstream": adapter.rejected = True
    if failure == "contract-pin": options["expected_contract_sha256"] = "0" * 64
    if failure == "bindings-pin": options["bindings_source"] = replace(options["bindings_source"], manifest_sha256="0" * 64)
    if failure == "bindings-resealed":
        bound = options["bindings_source"].directory
        path = bound / "dynamic-bindings.json"
        original = path.read_bytes()
        substituted = original.replace(b"process:worker-1", b"process:substituted")
        assert substituted != original
        # Mutate this disposable fixture, then restore sealed custody so the
        # rejection must come from semantic replay rather than writable modes.
        assert (path.stat().st_mode & 0o777) == 0o400
        path.chmod(0o600)
        path.write_bytes(substituted)
        path.chmod(0o400)
        marker = bound / "SHA256SUMS"
        assert (marker.stat().st_mode & 0o777) == 0o400
        marker.chmod(0o600)
        marker.write_text("".join(f"{sha(p.read_bytes())}  {p.name}\n" for p in sorted(bound.iterdir()) if p.name != "SHA256SUMS"))
        marker.chmod(0o400)
        options["bindings_source"] = replace(options["bindings_source"], manifest_sha256=sha(marker.read_bytes()))
    if failure == "state-pin": options["workflow_sources"] = (replace(options["workflow_sources"][0], manifest_sha256="0" * 64),)
    if failure == "state-run": options["run_id"] = "another-run"
    with pytest.raises(ValueError, match="package replay disagrees" if failure == "bindings-resealed" else None):
        materialize_task_authority_stream_package(destination=tmp_path / "out", **options)
    assert not (tmp_path / "out").exists()
    assert not (tmp_path / "out.partial/SHA256SUMS").exists()


@pytest.mark.parametrize("failure", ["summary", "classification", "timeline", "runtime", "upstream"])
def test_independent_replay_rejects_even_resealed_substitution(tmp_path, failure):
    options, adapter = fixture(tmp_path)
    output = tmp_path / "evaluation"
    report = materialize_task_authority_stream_package(destination=output, **options)
    runtime = "a" * 64
    if failure == "runtime": runtime = "b" * 64
    elif failure == "upstream": adapter.rejected = True
    else:
        name = {"summary": "summary.json", "classification": "classifications.jsonl", "timeline": "workflow-state-timelines.json"}[failure]
        path = output / name
        path.chmod(0o600)
        if failure == "summary":
            value = json.loads(path.read_bytes())
            value["observation_count"] = 0
            path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n")
        elif failure == "classification":
            path.write_bytes(path.read_bytes().replace(b'"required"', b'"outside-contract"'))
        else:
            path.write_bytes(path.read_bytes().replace(b'"execute"', b'"diagnose"'))
        path.chmod(0o400)
        marker = output / "SHA256SUMS"
        marker.chmod(0o600)
        marker.write_text("".join(f"{sha(p.read_bytes())}  {p.name}\n" for p in sorted(output.iterdir()) if p.name != "SHA256SUMS"))
        marker.chmod(0o400)
        report["manifest_sha256"] = sha(marker.read_bytes())
    with pytest.raises(ValueError):
        verify_task_authority_stream_package(directory=output, expected_manifest_sha256=report["manifest_sha256"],
            adapter=adapter, reconstructor_path=options["reconstructor_path"], runtime_sha256=runtime, scratch_root=tmp_path)


def test_existing_failed_prefix_or_final_is_never_replaced(tmp_path):
    options, _ = fixture(tmp_path)
    output = tmp_path / "evaluation"
    partial = tmp_path / "evaluation.partial"
    partial.mkdir()
    (partial / "retained").write_bytes(b"failure evidence")
    with pytest.raises(FileExistsError):
        materialize_task_authority_stream_package(destination=output, **options)
    assert (partial / "retained").read_bytes() == b"failure evidence"


def test_input_change_after_classification_prevents_sealing(tmp_path, monkeypatch):
    import src.ambit.task_authority_stream_package as module
    options, adapter = fixture(tmp_path)
    original = module.evaluate_authority_streams
    def mutate(**kwargs):
        result = original(**kwargs)
        adapter.path.write_bytes(b"changed after classification\n")
        return result
    monkeypatch.setattr(module, "evaluate_authority_streams", mutate)
    with pytest.raises(ValueError, match="stream changed"):
        materialize_task_authority_stream_package(destination=tmp_path / "out", **options)
    assert not (tmp_path / "out").exists()
    assert (tmp_path / "out.partial/classifications.jsonl").exists()
    assert not (tmp_path / "out.partial/SHA256SUMS").exists()
