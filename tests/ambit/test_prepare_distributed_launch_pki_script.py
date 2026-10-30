from __future__ import annotations

import stat
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/prepare_distributed_launch_pki_v01.sh"


def _text() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def test_pki_builder_is_directly_executable() -> None:
    assert stat.S_IMODE(SCRIPT.stat().st_mode) == 0o755


def test_pki_build_is_write_once_short_lived_and_separates_private_keys() -> None:
    text = _text()
    assert "set -eu" in text
    assert "umask 077" in text
    assert "refusing to replace existing PKI destination" in text
    assert "AMBIT_PKI_VALIDITY_DAYS:-7" in text
    assert '"$validity_days" -gt 30' in text
    assert "rsa_keygen_bits:3072" in text
    assert "extendedKeyUsage=serverAuth" in text
    assert "extendedKeyUsage=clientAuth" in text
    assert "subjectAltName=DNS:$coordinator" in text
    assert "subjectAltName=DNS:$node" in text
    assert 'chmod 0400 "$temporary/ca/ca.key"' in text
    assert '"$temporary/coordinator/coordinator.key"' in text
    assert '"$temporary"/nodes/*.key' in text
    assert "ambit_distributed_pki_nodes:" in text
    assert "certificate_sha256:" in text
    assert "certificate_der_sha256:" in text
    assert "private_key_sha256:" in text
    assert "ambit_cluster_identity_nodes:" in text


def test_pki_build_emits_a_complete_content_manifest() -> None:
    text = _text()
    assert "SHA256SUMS" in text
    assert "pki-variables.yml" in text
    assert "pki-provenance.txt" in text
    assert "find ca coordinator nodes -type f" in text
    assert "LC_ALL=C sort" in text
    assert "manifest_sha256=" in text
