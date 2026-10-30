from __future__ import annotations

import hashlib
import json
from dataclasses import replace

import pytest

from src.ambit.lammps_agent_controller import (
    LammpsAgentAction,
    LammpsAgentDecision,
    LammpsAgentTurn,
)
from src.ambit.schemas.workflow_tool_protocol import WorkflowToolName
from src.ambit.storage.jsonl_lammps_agent_transcript import (
    LammpsAgentTranscriptDecodeError,
    decode_lammps_agent_transcript,
    encode_lammps_agent_transcript,
)
from tests.ambit.test_jsonl_workflow_tool_journal import exchanges


def turns() -> tuple[LammpsAgentTurn, ...]:
    tool_payload = b"workspace prepared\n"
    original = exchanges()[0]
    exchange = replace(
        original,
        result=replace(
            original.result,
            payload_sha256=hashlib.sha256(tool_payload).hexdigest(),
        ),
    )
    return (
        LammpsAgentTurn(
            decision=LammpsAgentDecision(
                action=LammpsAgentAction(WorkflowToolName.PREPARE_RUN),
                response_payload=b'{"tool":"prepare_run"}\n',
                input_tokens=31,
                output_tokens=7,
            ),
            exchange=exchange,
            payload=tool_payload,
        ),
    )


def test_transcript_round_trips_exact_model_and_tool_bytes() -> None:
    payload = encode_lammps_agent_transcript(turns())

    decoded = decode_lammps_agent_transcript(
        payload,
        exchanges=tuple(item.exchange for item in turns()),
    )

    assert decoded == turns()
    assert payload.endswith(b"\n")
    record = json.loads(payload)
    assert record["sequence"] == 1
    assert record["response_sha256"]
    assert record["tool_payload_sha256"]


@pytest.mark.parametrize(
    "field",
    ("response_base64", "response_sha256", "tool_payload_base64"),
)
def test_transcript_rejects_byte_or_digest_tampering(field: str) -> None:
    record = json.loads(encode_lammps_agent_transcript(turns()))
    record[field] = "Y2hhbmdlZA==" if field.endswith("base64") else "0" * 64
    changed = (
        json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")

    with pytest.raises(LammpsAgentTranscriptDecodeError, match="digest"):
        decode_lammps_agent_transcript(
            changed,
            exchanges=tuple(item.exchange for item in turns()),
        )


def test_transcript_rejects_action_that_disagrees_with_trusted_exchange() -> None:
    record = json.loads(encode_lammps_agent_transcript(turns()))
    record["action"]["tool"] = "complete_run"
    changed = (
        json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")

    with pytest.raises(LammpsAgentTranscriptDecodeError, match="action disagrees"):
        decode_lammps_agent_transcript(
            changed,
            exchanges=tuple(item.exchange for item in turns()),
        )


def test_transcript_rejects_noncanonical_json_and_exchange_count() -> None:
    payload = encode_lammps_agent_transcript(turns())
    pretty = (json.dumps(json.loads(payload)) + "\n").encode("utf-8")

    with pytest.raises(LammpsAgentTranscriptDecodeError, match="noncanonical"):
        decode_lammps_agent_transcript(
            pretty,
            exchanges=tuple(item.exchange for item in turns()),
        )
    with pytest.raises(LammpsAgentTranscriptDecodeError, match="count"):
        decode_lammps_agent_transcript(payload, exchanges=())
