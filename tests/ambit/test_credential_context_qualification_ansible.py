from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from src.ambit.storage.json_credential_context_configuration import (
    decode_credential_classification_manifest,
)


ROOT = Path(__file__).parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "credential_context_qualification_v01.yml"
CLASSIFICATION = (
    ROOT / "deploy" / "ansible" / "credential_context_classification_v01.json"
)


def test_classification_is_canonical_and_contains_no_value() -> None:
    payload = CLASSIFICATION.read_bytes()
    manifest = decode_credential_classification_manifest(payload)

    assert manifest.rules[0].carrier_label == "synthetic-service-token"
    assert b"AMBIT_SYNTHETIC_TOKEN" in payload
    assert b"ambit-credential-qualification-value" not in payload


def test_qualification_playbook_is_single_host_digest_bound_and_private() -> None:
    payload = PLAYBOOK.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.credential_context_capture_cli" in payload
    assert "src.ambit.credential_context_capture_verify_cli" in payload
    assert "src.ambit.credential_context_qualification_campaign_cli" in payload
    assert "AMBIT_SYNTHETIC_TOKEN" in payload
    assert "no_log: true" in payload
    assert "collected-empty" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "! -name SHA256SUMS.partial" in payload
    assert "force: true" not in payload


def test_ansible_accepts_qualification_playbook_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
