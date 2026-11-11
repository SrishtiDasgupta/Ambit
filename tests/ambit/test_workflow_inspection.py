from __future__ import annotations

import base64
import errno
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.workflow_inspection_request import WorkflowInspectionRequest
from src.ambit.workflow_inspection import inspect_workflow_path
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName, WorkflowToolResultOutcome
from src.ambit.lammps_workflow_harness import LammpsWorkflowHarness
from src.ambit.storage.jsonl_workflow_tool_journal import decode_workflow_tool_journal, encode_workflow_tool_journal
from tests.ambit.test_lammps_workflow_backend_linux import backend
from tests.ambit.test_lammps_workflow_harness import call


def request(path=".", *, operation="list", scope="workspace", offset=0, limit=10):
    return WorkflowInspectionRequest(scope=scope, path=path, operation=operation, offset=offset, limit=limit)


@pytest.mark.parametrize("changes", [
    {"path": "../other"}, {"path": "/etc/passwd"}, {"path": "a/../b"},
    {"path": "a//b"}, {"path": ""}, {"path": "a\x00b"},
    {"scope": "other-run"}, {"limit": True}, {"limit": 0},
    {"operation": "write"}, {"offset": -1}, {"offset": 1},
    {"limit": 257}, {"operation": "read", "limit": 65537},
])
def test_request_rejects_escape_ambiguous_shape_and_excessive_work(changes):
    with pytest.raises(ValueError):
        request(**changes)


def test_read_preserves_arbitrary_bytes_offset_and_truncation(tmp_path):
    payload = b"prefix\x00\xffsuffix"
    (tmp_path / "unlisted-diagnostic.bin").write_bytes(payload)
    selected = request("unlisted-diagnostic.bin", operation="read", offset=6, limit=2)
    result = inspect_workflow_path(tmp_path, selected)
    assert result["request"] == selected.as_document()
    assert base64.b64decode(result["content_base64"]) == b"\x00\xff"
    assert result["bytes_returned"] == 2
    assert result["truncated"] is True
    assert result["changed_during_read"] is False
    assert selected == WorkflowInspectionRequest.from_document(selected.as_document())
    with pytest.raises(ValueError):
        WorkflowInspectionRequest.from_document({**selected.as_document(), "extra": 1})


def test_listing_is_bounded_and_does_not_follow_external_links(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "external").symlink_to(tmp_path / "private")
    (root / "log").write_text("log")
    result = inspect_workflow_path(root, request(limit=1))
    assert len(result["entries"]) == 1
    assert result["truncated"] is True
    result = inspect_workflow_path(root, request(limit=10))
    assert result["entries"] == ["external", "log"]
    assert result["truncated"] is False


def test_missing_file_and_symlink_escape_remain_failed_inspections(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    (tmp_path / "secret").write_text("must not read")
    (root / "link").symlink_to(tmp_path, target_is_directory=True)
    (root / "final-link").symlink_to(tmp_path / "secret")
    for path in ("link/secret", "final-link"):
        result = inspect_workflow_path(root, request(path, operation="read"))
        assert result["status"] == "failed"
        assert "content_base64" not in result
        assert result["errno"] in (errno.ELOOP, errno.ENOTDIR)
    result = inspect_workflow_path(root, request("absent", operation="read"))
    assert result["errno"] == errno.ENOENT
    assert result["status"] == "failed"


def test_special_file_read_does_not_block_or_return_a_success(tmp_path):
    os.mkfifo(tmp_path / "fifo")
    result = inspect_workflow_path(tmp_path, request("fifo", operation="read"))
    assert result["status"] == "failed"
    assert result["error"] == "not-a-regular-file"


def test_empty_and_eof_reads_are_successes_not_missing_artifacts(tmp_path):
    (tmp_path / "empty").write_bytes(b"")
    result = inspect_workflow_path(tmp_path, request("empty", operation="read", offset=20))
    assert result["status"] == "succeeded"
    assert result["content_base64"] == ""
    assert result["bytes_returned"] == 0
    assert result["truncated"] is False


def test_scratch_scope_is_independent_of_workspace_and_obeys_call_budget(tmp_path):
    value, _, facts = backend(tmp_path, prepare=False)
    harness = LammpsWorkflowHarness(facts=facts, backend=value)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    (Path(facts.scratch_path) / "diagnostic").write_bytes(b"scratch\n")
    (Path(facts.workspace_path) / "diagnostic").write_bytes(b"workspace\n")
    inspection = request("diagnostic", scope="scratch", operation="read", limit=64)
    for _ in range(6):
        response = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=inspection))
        assert base64.b64decode(json.loads(response.payload)["content_base64"]) == b"scratch\n"
    exhausted = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=inspection))
    assert exhausted.exchange.result.reason == "tool-occurrence-limit-exceeded"
    assert exhausted.payload is None


def test_backend_and_journal_preserve_non_catalogued_inspection_and_real_error(tmp_path):
    value, scheduler, facts = backend(tmp_path, prepare=False)
    harness = LammpsWorkflowHarness(facts=facts, backend=value)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    (scheduler.attempt / "extra-diagnostic.txt").write_bytes(b"diagnostic\n")
    inspection = request("attempts/attempt-1/extra-diagnostic.txt", operation="read", limit=64)
    response = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=inspection))
    assert response.exchange.result.outcome is WorkflowToolResultOutcome.SUCCEEDED
    assert base64.b64decode(json.loads(response.payload)["content_base64"]) == b"diagnostic\n"
    assert response.exchange.call.inspection == inspection
    failed = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=replace(inspection, path="missing")))
    assert failed.exchange.result.outcome is WorkflowToolResultOutcome.FAILED
    assert json.loads(failed.payload)["errno"] == errno.ENOENT
    assert decode_workflow_tool_journal(encode_workflow_tool_journal(harness.exchanges)) == harness.exchanges


def test_missing_request_and_wrong_tool_are_rejected_before_backend(tmp_path):
    value, _, facts = backend(tmp_path, prepare=False)
    harness = LammpsWorkflowHarness(facts=facts, backend=value)
    response = harness.execute(replace(call(harness, WorkflowToolName.GET_RUN_CONTEXT), inspection=request()))
    assert response.exchange.result.reason == "inspection-request-not-admitted"
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    response = harness.execute(call(harness, WorkflowToolName.INSPECT_PATH))
    assert response.exchange.result.reason == "inspection-request-required"


def test_inspection_survives_model_checkpoint_and_transcript(tmp_path):
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel
    from src.ambit.lammps_agent_controller import LammpsAgentTurn
    from src.ambit.lammps_agent_controller_package import _decision_checkpoint_payload, _decode_decision_checkpoint
    from src.ambit.storage.jsonl_lammps_agent_transcript import encode_lammps_agent_transcript, decode_lammps_agent_transcript, LammpsAgentTranscriptDecodeError
    from tests.ambit.test_lammps_agent_model_adapter import canonical, request as model_request, response, Transport

    inspection = request()
    document = json.loads(response())
    document["action"].update(tool="inspect_path", inspection=inspection.as_document())
    decision = CanonicalLammpsAgentModel(Transport(canonical(document))).decide(model_request())
    assert decision.action.inspection == inspection
    assert _decode_decision_checkpoint(_decision_checkpoint_payload(2, decision), sequence=2) == decision
    value, _, facts = backend(tmp_path, prepare=False)
    harness = LammpsWorkflowHarness(facts=facts, backend=value)
    harness.execute(call(harness, WorkflowToolName.PREPARE_RUN))
    result = harness.execute(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=inspection))
    turn = LammpsAgentTurn(decision=decision, exchange=result.exchange, payload=result.payload)
    encoded = encode_lammps_agent_transcript((turn,))
    assert decode_lammps_agent_transcript(encoded, exchanges=(turn.exchange,)) == (turn,)
    changed = replace(turn.exchange, call=replace(turn.call, inspection=replace(inspection, limit=2)))
    with pytest.raises(LammpsAgentTranscriptDecodeError, match="action disagrees"):
        decode_lammps_agent_transcript(encoded, exchanges=(changed,))


def test_model_does_not_default_a_missing_inspection_field():
    from src.ambit.lammps_agent_model_adapter import CanonicalLammpsAgentModel, LammpsAgentModelAdapterError
    from tests.ambit.test_lammps_agent_model_adapter import canonical, request as model_request, response, Transport

    document = json.loads(response())
    del document["action"]["inspection"]
    with pytest.raises(LammpsAgentModelAdapterError, match="field set"):
        CanonicalLammpsAgentModel(Transport(canonical(document))).decide(model_request())


def test_begin_tool_proposal_commits_inspection_and_launch_before_execution():
    from src.ambit.controller_capture_transport import ControllerCaptureClient
    from tests.ambit.test_lammps_workflow_harness import Backend, runtime_facts
    from src.ambit.schemas.workflow_launch_request import WorkflowLaunchRequest

    class RecordingClient(ControllerCaptureClient):
        def _send(self, stage, kind, payload):
            self.last_payload = json.loads(payload)

    harness = LammpsWorkflowHarness(facts=runtime_facts(), backend=Backend())
    client = RecordingClient(run_id=harness.facts.run_id, socket_path=Path("/fixture/socket"))
    inspection = request("diagnostic.txt", operation="read", limit=20)
    client.before_tool(replace(call(harness, WorkflowToolName.INSPECT_PATH), inspection=inspection))
    assert client.last_payload["inspection"] == inspection.as_document()
    assert client.last_payload["launch"] is None
    launch = WorkflowLaunchRequest(nodes=1, tasks=1)
    client.before_tool(replace(call(harness, WorkflowToolName.SUBMIT_ATTEMPT), launch=launch))
    assert client.last_payload["inspection"] is None
    assert client.last_payload["launch"] == launch.as_document()
