from __future__ import annotations

import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.schemas.pilot_apptainer_invocation_barrier import (
    ApptainerInvocationBarrierRecord,
    ApptainerInvocationBarrierRecordType,
    PilotApptainerInvocationBarrierError,
)
from src.ambit.storage.pilot_apptainer_invocation_barrier_store import (
    PilotApptainerInvocationBarrierStoreError,
    decode_apptainer_invocation_barrier,
    encode_apptainer_invocation_barrier,
    publish_apptainer_invocation_barrier,
    read_apptainer_invocation_barrier,
)


RUN_ID = "ambit-invocation-barrier-test-001"
NONCE = "a" * 64
SIF_SHA = "b" * 64
COMMAND_SHA = "c" * 64
INVOCATION_ID = "apptainer-invocation-sha256:" + "d" * 64


def ready() -> ApptainerInvocationBarrierRecord:
    return ApptainerInvocationBarrierRecord(
        record_type=ApptainerInvocationBarrierRecordType.READY,
        run_id=RUN_ID,
        nonce=NONCE,
        invocation_ordinal=1,
        sif_sha256=SIF_SHA,
        command_argv_sha256=COMMAND_SHA,
    )


def release() -> ApptainerInvocationBarrierRecord:
    return replace(
        ready(),
        record_type=ApptainerInvocationBarrierRecordType.RELEASE,
        invocation_identity=INVOCATION_ID,
    )


def test_ready_bytes_exactly_match_the_frozen_c_witness_shape() -> None:
    expected = (
        '{"command_argv_sha256":"' + COMMAND_SHA
        + '","invocation_ordinal":1,"nonce":"' + NONCE
        + '","record_type":"invocation-ready","run_id":"' + RUN_ID
        + '","schema_version":"ambit.pilot-apptainer-invocation-barrier/v0.1"'
        + ',"sif_sha256":"' + SIF_SHA + '"}\n'
    ).encode()

    assert encode_apptainer_invocation_barrier(ready()) == expected
    assert decode_apptainer_invocation_barrier(expected) == ready()


def test_release_requires_one_qualified_invocation_identity() -> None:
    payload = encode_apptainer_invocation_barrier(release())

    assert decode_apptainer_invocation_barrier(payload) == release()
    with pytest.raises(PilotApptainerInvocationBarrierError):
        replace(ready(), invocation_identity=INVOCATION_ID)
    with pytest.raises(PilotApptainerInvocationBarrierError):
        replace(release(), invocation_identity=None)


def test_codec_rejects_unknown_noncanonical_or_mismatched_bytes() -> None:
    payload = encode_apptainer_invocation_barrier(ready())
    bad = (
        payload.replace(b'"invocation_ordinal":1', b'"extra":1,"invocation_ordinal":1'),
        payload.replace(b'":', b'": ', 1),
        payload[:-1],
    )
    for item in bad:
        with pytest.raises(PilotApptainerInvocationBarrierStoreError):
            decode_apptainer_invocation_barrier(item)


def test_store_publishes_once_with_private_mode_and_reads_exact_identity(
    tmp_path: Path,
) -> None:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)

    published = publish_apptainer_invocation_barrier(root, release())

    assert published.name == "invocation-release.json"
    assert stat.S_IMODE(published.stat().st_mode) == 0o600
    assert read_apptainer_invocation_barrier(
        root,
        expected_type=ApptainerInvocationBarrierRecordType.RELEASE,
        expected_run_id=RUN_ID,
        expected_nonce=NONCE,
        expected_invocation_ordinal=1,
    ) == release()
    with pytest.raises(PilotApptainerInvocationBarrierStoreError):
        publish_apptainer_invocation_barrier(root, release())


def test_store_rejects_symlink_and_wrong_mode(tmp_path: Path) -> None:
    root = tmp_path / "coordination"
    root.mkdir(mode=0o700)
    outside = tmp_path / "outside"
    outside.write_bytes(encode_apptainer_invocation_barrier(ready()))
    target = root / "invocation-ready.json"
    target.symlink_to(outside)

    with pytest.raises(PilotApptainerInvocationBarrierStoreError):
        read_apptainer_invocation_barrier(
            root,
            expected_type=ApptainerInvocationBarrierRecordType.READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            expected_invocation_ordinal=1,
        )
    target.unlink()
    target.write_bytes(encode_apptainer_invocation_barrier(ready()))
    os.chmod(target, 0o644)
    with pytest.raises(PilotApptainerInvocationBarrierStoreError):
        read_apptainer_invocation_barrier(
            root,
            expected_type=ApptainerInvocationBarrierRecordType.READY,
            expected_run_id=RUN_ID,
            expected_nonce=NONCE,
            expected_invocation_ordinal=1,
        )
