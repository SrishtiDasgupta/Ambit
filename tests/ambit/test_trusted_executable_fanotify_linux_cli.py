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


@pytest.mark.parametrize('mark_scope,schema', [('mount', 'v0.1'), ('filesystem', 'v0.2')])
def test_collect_cli_carries_selected_scope_into_real_writer_and_verifier(tmp_path, monkeypatch, mark_scope, schema):
    from src.ambit import trusted_executable_fanotify_linux_cli as module
    from src.ambit.storage.json_trusted_executable_handoff import decode_trusted_executable_handoff_stream
    from tests.ambit.test_trusted_executable_fanotify_linux import _Backend
    created = []

    class Backend(_Backend):
        def __init__(self, mounts, *, mark_scope):
            super().__init__(())
            self.mark_scope = mark_scope
            created.append((mounts, mark_scope, self))

        def poll(self, timeout):
            module._STOP = True
            return super().poll(timeout)

    monkeypatch.setattr(module, 'LinuxFanotifyBackend', Backend)
    monkeypatch.setattr(module.socket, 'gethostname', lambda: context().source_host)
    monkeypatch.setattr(module, '_observed_boot_id', lambda: context().boot_id)
    monkeypatch.setattr(module.signal, 'signal', lambda *_: None)
    reader, writer = os.pipe()
    try:
        result = main(['collect', '--run-id', context().run_id,
            '--source-host', context().source_host, '--boot-id', context().boot_id,
            '--producer-instance-id', context().producer_instance_id,
            '--target-cgroup', context().target_cgroup_path, '--scope', context().scope_match,
            '--watch-mount', '/', '--mark-scope', mark_scope, '--trust-domain', context().trust_domain,
            '--partial-output', str(tmp_path / 'partial'), '--final-output', str(tmp_path / 'final'),
            '--ready-fd', str(writer)])
        assert result == 0
        assert os.read(reader, 1024) == module._READY
    finally:
        os.close(reader)
        try: os.close(writer)
        except OSError: pass
    assert created[0][:2] == (('/',), mark_scope)
    assert created[0][2].closed
    records = decode_trusted_executable_handoff_stream((tmp_path / 'final').read_bytes())
    assert records[0].mark_scope == mark_scope
    assert records[0].schema_version == 'ambit.trusted-executable-handoff/' + schema
    assert records[-1].observations_written == 0  # A clean empty stream does not establish coverage.
