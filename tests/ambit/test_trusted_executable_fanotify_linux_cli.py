from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from src.ambit.storage.json_trusted_executable_handoff import (
    encode_trusted_executable_handoff_record,
    encode_trusted_executable_handoff_stream,
)
from src.ambit.trusted_executable_fanotify_linux_cli import main
from tests.ambit.test_trusted_executable_handoff import (
    context,
    observation,
    terminal,
)


def test_independently_verifies_digest_identity_and_accounting(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    evidence = tmp_path / "handoff.jsonl"
    payload = encode_trusted_executable_handoff_stream(
        (context(), observation(), terminal())
    )
    evidence.write_bytes(payload)
    evidence.chmod(0o600)

    result = main([
        "verify",
        "--input", str(evidence),
        "--sha256", hashlib.sha256(payload).hexdigest(),
        "--trusted-uid", str(os.getuid()),
        "--expected-run-id", context().run_id,
        "--expected-source-host", context().source_host,
        "--expected-boot-id", context().boot_id,
        "--expected-producer-instance-id", context().producer_instance_id,
        "--expected-context-sha256",
        hashlib.sha256(
            encode_trusted_executable_handoff_record(context())
        ).hexdigest(),
    ])

    assert result == 0
    assert '"verification":"pass"' in capsys.readouterr().out


def test_verifier_refuses_wrong_digest(tmp_path: Path) -> None:
    evidence = tmp_path / "handoff.jsonl"
    evidence.write_bytes(
        encode_trusted_executable_handoff_stream(
            (context(), observation(), terminal())
        )
    )
    evidence.chmod(0o600)

    assert main([
        "verify",
        "--input", str(evidence),
        "--sha256", "0" * 64,
        "--trusted-uid", str(os.getuid()),
        "--expected-run-id", context().run_id,
        "--expected-source-host", context().source_host,
        "--expected-boot-id", context().boot_id,
        "--expected-producer-instance-id", context().producer_instance_id,
        "--expected-context-sha256",
        hashlib.sha256(
            encode_trusted_executable_handoff_record(context())
        ).hexdigest(),
    ]) == 3
