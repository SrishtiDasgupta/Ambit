from __future__ import annotations

import json
import stat

import pytest

from src.ambit.storage.json_pilot_task_ancestry import (
    PilotTaskAncestryDecodeError,
    decode_pilot_task_ancestry,
    encode_pilot_task_ancestry,
    read_pilot_task_ancestry,
    write_pilot_task_ancestry,
)
from tests.ambit.test_pilot_task_ancestry_normalizer import execute, fork, normalize, observed


def result():
    return normalize(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        execute(3, 100, 100, 101, b"/usr/bin/apptainer"),
    )


def test_canonical_codec_round_trips_all_task_process_and_exec_fields() -> None:
    payload = encode_pilot_task_ancestry(result())
    decoded = decode_pilot_task_ancestry(payload)
    assert decoded == result()
    assert encode_pilot_task_ancestry(decoded) == payload


def test_decoder_rejects_unknown_fields_and_noncanonical_json() -> None:
    data = json.loads(encode_pilot_task_ancestry(result()))
    data["invented"] = True
    with pytest.raises(PilotTaskAncestryDecodeError):
        decode_pilot_task_ancestry(
            (json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(PilotTaskAncestryDecodeError, match="canonical"):
        decode_pilot_task_ancestry(json.dumps(
            json.loads(encode_pilot_task_ancestry(result()))
        ).encode())


def test_write_is_private_write_once_and_readable(tmp_path) -> None:
    path = tmp_path / "task-ancestry.json"
    write_pilot_task_ancestry(path, result())
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert read_pilot_task_ancestry(path) == result()
    with pytest.raises(FileExistsError):
        write_pilot_task_ancestry(path, result())
