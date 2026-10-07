from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.storage.json_pilot_task_process_projection import (
    PilotTaskProcessProjectionDecodeError,
    decode_pilot_task_process_projection,
    encode_pilot_task_process_projection,
    read_pilot_task_process_projection,
    write_pilot_task_process_projection,
)
from tests.ambit.test_pilot_task_process_projection import SOURCE_SHA256
from src.ambit.pilot_task_process_projection import project_pilot_tasks_and_processes
from tests.ambit.test_pilot_task_ancestry_normalizer import execute, fork, normalize, observed


def value():
    ancestry = normalize(
        fork(1, 100, 101, 100),
        observed(2, 101, 100),
        fork(3, 100, 200, 100),
        execute(4, 200, 200, 200, b"/bin/worker"),
    )
    return project_pilot_tasks_and_processes(
        ancestry=ancestry,
        source_task_ancestry_sha256=SOURCE_SHA256,
    )


def test_projection_json_round_trip_is_exact_and_write_once(tmp_path) -> None:
    expected = value()
    payload = encode_pilot_task_process_projection(expected)
    assert payload.endswith(b"\n")
    assert decode_pilot_task_process_projection(payload) == expected

    path = tmp_path / "task-process-projection.json"
    write_pilot_task_process_projection(path, expected)
    assert read_pilot_task_process_projection(path) == expected
    assert (path.stat().st_mode & 0o777) == 0o600
    with pytest.raises(FileExistsError):
        write_pilot_task_process_projection(path, expected)


def test_projection_decoder_rejects_noncanonical_or_unknown_fields() -> None:
    payload = encode_pilot_task_process_projection(value())
    with pytest.raises(PilotTaskProcessProjectionDecodeError):
        decode_pilot_task_process_projection(payload + b" ")
    with pytest.raises(PilotTaskProcessProjectionDecodeError):
        decode_pilot_task_process_projection(payload.replace(b'"run_id":', b'"extra":1,"run_id":'))
