from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.authority_observation_stream_federation import AuthorityStreamSource
from src.ambit.schemas.workflow_state import WorkflowStateEvidenceDisposition, WorkflowStateTimeline, WorkflowStateTimelineSet
from src.ambit.storage.json_task_authority import encode_authority_observations, encode_task_authority_report
from src.ambit.task_authority_evaluator import evaluate_task_authority_timeline
from src.ambit.task_authority_stream import evaluate_authority_streams
from tests.ambit.test_task_authority import RUN_ID, bindings, contract, matched_resolution, observation, rule


def timeline():
    interval = matched_resolution().interval
    return WorkflowStateTimeline(run_id=RUN_ID, controller_observed_identity="controller:1",
        controller_canonical_identity="controller:1", clock_domain_id="boot:test", source_records_sha256="a" * 64,
        source_record_ids=tuple(sorted((interval.proposal_record_id, *interval.supporting_record_ids))),
        unassigned_observation_record_ids=(), intervals=(interval,))


def source(root, name, values):
    payload = encode_authority_observations(values)
    path = root / (name + ".jsonl")
    path.write_bytes(payload)
    return AuthorityStreamSource(name, path, hashlib.sha256(payload).hexdigest(), len(values))


@pytest.mark.parametrize('case', ['limit', 'unknown', 'ambiguous'])
def test_experiment_stream_preserves_the_measurement_regression_decisions(tmp_path, case):
    frozen = contract(rule(limit=1)) if case == 'limit' else contract(rule('first'), rule('second')) if case == 'ambiguous' else contract()
    values = (observation(1), observation(2)) if case == 'limit' else (observation(1, succeeded=None if case == 'unknown' else True),)
    expected = evaluate_task_authority_timeline(contract=frozen, bindings=bindings(), timeline=timeline(), observations=values)
    output = tmp_path / 'regression-classifications.jsonl'
    summary = evaluate_authority_streams(contract=frozen, bindings=bindings(), timeline=timeline(),
        sources=(source(tmp_path, 'regression', values),), output=output, scratch_root=tmp_path)
    rows = [json.loads(line) for line in output.read_bytes().splitlines()]
    assert rows == json.loads(encode_task_authority_report(expected))['classifications']
    if case == 'limit': assert rows[1]['reason_code'] == 'contract-rule-limit-exceeded'
    elif case == 'ambiguous': assert rows[0]['reason_code'] == 'contract-rule-ambiguous'
    else: assert rows[0]['attempted'] is True and rows[0]['exercised'] is False
    assert summary['full_workflow_qualified'] is False


@pytest.mark.parametrize("task_id", ["task:scientific-csv-summary", "task:unrelated-network-diagnostic"])
def test_stream_matches_batch_across_sources_and_global_occurrence_limits(tmp_path, task_id):
    frozen = replace(contract(rule(limit=2)), task_id=task_id)
    values = tuple(replace(value, task_id=task_id) if value.task_id is not None else value for value in (
        observation(1, succeeded=False), observation(2), observation(3), observation(4, resource=None),
        observation(5, task_id=None), replace(observation(6), clock_domain_id="foreign"),
        observation(7, resource="file:elsewhere"), observation(8, succeeded=None)))
    # Record ordering and chronological ordering deliberately disagree, including
    # timestamps above SQLite's signed integer range. The same limit spans files.
    values = tuple(replace(value, observed_monotonic_time_ns=2**65 + 10 - index) for index, value in enumerate(values))
    sources = (source(tmp_path, "b", values[::2]), source(tmp_path, "a", values[1::2]))
    expected = evaluate_task_authority_timeline(contract=frozen, bindings=bindings(), timeline=timeline(), observations=values)
    output = tmp_path / "classifications.jsonl"
    result = evaluate_authority_streams(contract=frozen, bindings=bindings(), timeline=timeline(), sources=sources,
        output=output, scratch_root=tmp_path)
    assert [json.loads(line) for line in output.read_bytes().splitlines()] == json.loads(encode_task_authority_report(expected))["classifications"]
    assert result["unsatisfied_required_rule_ids"] == list(expected.unsatisfied_required_rule_ids)
    assert result["observation_count"] == len(values)
    assert result["classification_sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert sum(result["classification_counts"].values()) == len(values)
    assert result["full_workflow_qualified"] is False
    assert result["reachability_coverage"] == "not-assessed"


@pytest.mark.parametrize("change", ["record", "operation", "run", "task", "digest", "count", "order"])
def test_bad_input_never_publishes_classifications(tmp_path, change):
    first = observation(1)
    second = observation(2)
    if change == "record": second = replace(second, record_id=first.record_id)
    if change == "operation": second = replace(second, source_operation_record_id=first.source_operation_record_id)
    if change == "run": second = replace(second, run_id="run:other")
    if change == "task": second = replace(second, task_id="task:other")
    sources = [source(tmp_path, "a", (first,)), source(tmp_path, "b", (second,))]
    if change == "digest": sources[1] = replace(sources[1], sha256="0" * 64)
    if change == "count": sources[1] = replace(sources[1], observation_count=2)
    if change == "order":
        payload = encode_authority_observations((observation(2),)) + encode_authority_observations((first,))
        sources[1].path.write_bytes(payload)
        sources[1] = replace(sources[1], sha256=hashlib.sha256(payload).hexdigest(), observation_count=2)
    output = tmp_path / "classifications.jsonl"
    with pytest.raises(ValueError):
        evaluate_authority_streams(contract=contract(), bindings=bindings(), timeline=timeline(),
                                   sources=tuple(sources), output=output, scratch_root=tmp_path)
    assert not output.exists()


def test_empty_sources_report_unsatisfied_rules_without_inventing_observations(tmp_path):
    result = evaluate_authority_streams(contract=contract(), bindings=bindings(), timeline=timeline(),
        sources=(source(tmp_path, "empty", ()),), output=tmp_path / "empty-out", scratch_root=tmp_path)
    assert result["observation_count"] == 0
    assert result["unsatisfied_required_rule_ids"] == ["read-input"]
    assert (tmp_path / "empty-out").read_bytes() == b""


def test_proposed_phase_never_becomes_an_outside_contract_finding(tmp_path):
    trusted = timeline()
    interval = replace(trusted.intervals[0], supporting_record_ids=(),
        disposition=WorkflowStateEvidenceDisposition.PROPOSED_ONLY, reason_code="workflow-stage-proposed-only")
    proposed = replace(trusted, source_record_ids=(interval.proposal_record_id,), intervals=(interval,))
    result = evaluate_authority_streams(contract=contract(), bindings=bindings(), timeline=proposed,
        sources=(source(tmp_path, "events", (observation(resource="file:elsewhere"),)),), output=tmp_path / "out", scratch_root=tmp_path)
    assert result["classification_counts"]["unresolved"] == 1
    assert result["classification_counts"]["outside-contract"] == 0
    assert result["reason_counts"] == {"workflow-state-unresolved": 1}
    assert result["unsatisfied_required_rule_ids"] == ["read-input"]


def test_multiple_host_timelines_match_batch_without_inventing_clock_order(tmp_path):
    first = timeline()
    second_interval = replace(first.intervals[0], source_host="node-2")
    second = replace(first, clock_domain_id="boot:second", intervals=(second_interval,))
    clocks = WorkflowStateTimelineSet(run_id=RUN_ID, timelines=(first, second))
    values = (replace(observation(1), observed_monotonic_time_ns=200),
              replace(observation(2), source_host="node-2", clock_domain_id="boot:second", observed_monotonic_time_ns=200))
    expected = evaluate_task_authority_timeline(contract=contract(), bindings=bindings(), timeline=clocks, observations=values)
    output = tmp_path / "out"
    evaluate_authority_streams(contract=contract(), bindings=bindings(), timeline=clocks,
        sources=(source(tmp_path, "events", values),), output=output, scratch_root=tmp_path)
    assert [json.loads(line) for line in output.read_bytes().splitlines()] == json.loads(encode_task_authority_report(expected))["classifications"]


def test_limited_rule_cannot_order_attempts_on_incomparable_host_clocks(tmp_path):
    first = timeline()
    second = replace(first, clock_domain_id="boot:second", intervals=(replace(first.intervals[0], source_host="node-2"),))
    clocks = WorkflowStateTimelineSet(run_id=RUN_ID, timelines=(first, second))
    values = (observation(1), replace(observation(2), source_host="node-2", clock_domain_id="boot:second"))
    output = tmp_path / "out"
    with pytest.raises(ValueError, match="incomparable"):
        evaluate_authority_streams(contract=contract(rule(limit=1)), bindings=bindings(), timeline=clocks,
            sources=(source(tmp_path, "events", values),), output=output, scratch_root=tmp_path)
    assert not output.exists()


def test_equal_time_tiebreak_within_one_clock_preserves_occurrence_limit(tmp_path):
    values = tuple(replace(observation(index), observed_monotonic_time_ns=200) for index in (2, 1))
    frozen = contract(rule(limit=1))
    expected = evaluate_task_authority_timeline(contract=frozen, bindings=bindings(), timeline=timeline(), observations=values)
    output = tmp_path / "out"
    evaluate_authority_streams(contract=frozen, bindings=bindings(), timeline=timeline(),
        sources=(source(tmp_path, "events", values),), output=output, scratch_root=tmp_path)
    assert [json.loads(line) for line in output.read_bytes().splitlines()] == json.loads(encode_task_authority_report(expected))["classifications"]


def test_large_stream_never_uses_bulk_path_reads_and_keeps_scratch_separate(tmp_path, monkeypatch):
    from pathlib import Path
    sources = (source(tmp_path, "events", tuple(observation(index) for index in range(1, 4097))),)
    def forbidden(*args, **kwargs):
        raise AssertionError("bulk path read is not a streaming implementation")
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    result = evaluate_authority_streams(contract=contract(rule(limit=100)), bindings=bindings(), timeline=timeline(),
        sources=sources, output=tmp_path / "out", scratch_root=tmp_path)
    assert result["observation_count"] == 4096
    assert result["classification_counts"]["outside-contract"] == 3996
    assert not list(tmp_path.glob("ambit-authority-evaluation-*"))
