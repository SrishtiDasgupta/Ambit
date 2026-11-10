"""Exercise shared federation/evaluation with independent declarative workloads."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.authority_observation_stream_federation import (
    AuthorityStreamSource, federate_authority_streams, verify_authority_stream_federation,
)
from src.ambit.schemas.state_change_records import WorkflowStageV02
from src.ambit.schemas.task_authority import AuthorityClassification
from src.ambit.schemas.workflow_state import WorkflowStateTimelineSet
from src.ambit.storage.json_task_authority import (
    decode_authority_observations, encode_authority_observations,
)
from src.ambit.task_authority_evaluator import evaluate_task_authority_timeline
from tests.ambit.test_authority_measurement import _timeline
from tests.ambit.test_task_authority import bindings, contract, observation, rule, selector


@pytest.mark.parametrize("task_id,operation,resource_type,stage,node_count", [
    ("task:dataset-summary", "filesystem.read-content", "file", WorkflowStageV02.EXECUTE, 1),
    ("task:service-report", "network.connect", "network-endpoint", WorkflowStageV02.DIAGNOSE, 3),
])
def test_same_engine_handles_distinct_workloads_and_preserves_unknowns(
    tmp_path: Path, task_id: str, operation: str, resource_type: str,
    stage: WorkflowStageV02, node_count: int,
) -> None:
    value_rule = replace(rule(), operation=operation, resource_type=resource_type,
                         stages=(stage,), initiator=selector(exact="process:worker"),
                         resource=selector(exact="resource:declared"))
    value_contract = replace(contract(value_rule), task_id=task_id)
    timelines = []
    sources = []
    for i in range(node_count):
        host, clock = f"node-{i}", f"boot:{i}"
        base = _timeline()
        interval = replace(base.intervals[0], source_host=host, stage=stage,
                           proposal_record_id=f"record-sha256:{900 + i * 10:064x}",
                           supporting_record_ids=(f"record-sha256:{901 + i * 10:064x}",))
        timelines.append(replace(base, clock_domain_id=clock,
                                 source_record_ids=(interval.proposal_record_id,
                                                    *interval.supporting_record_ids),
                                 intervals=(interval,)))
        allowed = replace(observation(i * 10 + 1), task_id=task_id,
                          source_host=host, clock_domain_id=clock,
                          operation=operation, resource_type=resource_type,
                          initiator_canonical_identity="process:worker",
                          resource_canonical_identity="resource:declared")
        unknown = replace(allowed, record_id=f"record-sha256:{i * 10 + 2:064x}",
                          source_operation_record_id=f"record-sha256:{i * 10 + 102:064x}",
                          resource_canonical_identity=None)
        outside = replace(allowed, record_id=f"record-sha256:{i * 10 + 3:064x}",
                          source_operation_record_id=f"record-sha256:{i * 10 + 103:064x}",
                          resource_canonical_identity="resource:other", succeeded=False)
        payload = encode_authority_observations((allowed, unknown, outside))
        path = tmp_path / f"node-{i}.jsonl"
        path.write_bytes(payload)
        sources.append(AuthorityStreamSource(f"node-{i}", path, hashlib.sha256(payload).hexdigest()))
    output = tmp_path / "merged.jsonl"
    created = federate_authority_streams(sources=tuple(sources), run_id=base.run_id, output=output)
    assert verify_authority_stream_federation(
        sources=tuple(sources), run_id=base.run_id, output=output,
        output_sha256=created["output_sha256"],
    ) == created
    observations = decode_authority_observations(output.read_bytes())
    timeline = WorkflowStateTimelineSet(run_id=base.run_id, timelines=tuple(timelines))
    report = evaluate_task_authority_timeline(
        contract=value_contract, bindings=bindings(), timeline=timeline, observations=observations,
    )
    for classification in (AuthorityClassification.REQUIRED,
                           AuthorityClassification.UNRESOLVED,
                           AuthorityClassification.OUTSIDE_CONTRACT):
        assert sum(item.classification is classification for item in report.classifications) == node_count
    assert sum(item.exercised for item in report.classifications) == 2 * node_count
    assert report.unsatisfied_required_rule_ids == ()


def test_native_adapter_replays_both_sources_and_refuses_unsupported_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    import json
    import src.ambit.lammps_native_observation_federation_cli as cli
    from tests.ambit.test_authority_observation_stream_source_replay import request

    a, b = request(tmp_path, "a"), request(tmp_path, "b")
    normalizer = tmp_path / "normalizer.py"
    normalizer.write_bytes(b"# pinned fixture\n")
    calls = []
    def execution(directory: Path, **kwargs: object) -> dict[str, object]:
        calls.append("execution")
        return {"run_id": "run:qualification", "observation_count": 1, "verification": "pass",
                "schema_version": "ambit.lammps-native-execution-authority/v0.3"}
    def resources(directory: Path) -> dict[str, object]:
        calls.append("resources")
        return {"run_id": "run:qualification", "observation_count": 1, "verification": "pass",
                "schema_version": "ambit.authority-resource-policy-package/v0.1"}
    monkeypatch.setattr(cli, "verify_lammps_native_execution_authority", execution)
    monkeypatch.setattr(cli, "verify_authority_resource_policy_package", resources)
    output = tmp_path / "out"
    args = [str(output), "--run-id", "run:qualification", "--replay-workers", "1", "--execution", str(a.directory),
            "--execution-manifest-sha256", a.manifest_sha256,
            "--resource-policy", str(b.directory), "--resource-policy-manifest-sha256", b.manifest_sha256,
            "--scheduler-normalizer", str(normalizer), "--scheduler-normalizer-sha256",
            hashlib.sha256(normalizer.read_bytes()).hexdigest()]
    assert cli.main(["create", *args]) == 0
    report = json.loads(capsys.readouterr().out)
    assert calls == ["execution", "resources"]
    assert report["observation_count"] == 2
    assert cli.main(["verify", *args, "--output-sha256", report["output_sha256"]]) == 0
    monkeypatch.setattr(cli, "verify_authority_resource_policy_package",
                        lambda directory: {**resources(directory), "schema_version": "unsupported"})
    assert cli.main(["verify", *args, "--output-sha256", report["output_sha256"]]) == 65
