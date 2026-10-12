from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.ambit.schemas.network_sensor_qualification import (
    build_network_qualification_matrix,
)
from src.ambit.storage.json_network_sensor_qualification import (
    NetworkQualificationDecodeError,
    decode_network_qualification_cell,
    encode_network_qualification_cell,
    network_qualification_cell_sha256,
    read_network_qualification_cell,
    write_network_qualification_cell,
)


def test_network_qualification_cell_round_trips_canonically() -> None:
    for cell in build_network_qualification_matrix():
        payload = encode_network_qualification_cell(cell)
        assert decode_network_qualification_cell(payload) == cell
        assert len(network_qualification_cell_sha256(cell)) == 64


def test_unknown_fields_and_noncanonical_bytes_are_rejected() -> None:
    payload = encode_network_qualification_cell(build_network_qualification_matrix()[0])
    value = json.loads(payload)
    value["unknown"] = True
    with pytest.raises(NetworkQualificationDecodeError, match="fields"):
        decode_network_qualification_cell(
            (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
        )
    with pytest.raises(NetworkQualificationDecodeError, match="noncanonical"):
        decode_network_qualification_cell(payload.rstrip(b"\n"))


def test_cell_storage_is_private_write_once_and_rejects_symlinks(tmp_path: Path) -> None:
    cell = build_network_qualification_matrix()[0]
    destination = tmp_path / "cell.json"
    write_network_qualification_cell(destination, cell)

    assert read_network_qualification_cell(destination) == cell
    assert destination.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_network_qualification_cell(destination, cell)

    link = tmp_path / "link.json"
    os.symlink(destination, link)
    with pytest.raises(NetworkQualificationDecodeError, match="regular file"):
        read_network_qualification_cell(link)
