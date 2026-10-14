from pathlib import Path

import yaml


PLAYBOOK = Path(
    "deploy/ansible/credential_context_qualification_binding_v01.yml"
)


def test_credential_binding_playbook_is_strict_and_replays_adapter() -> None:
    value = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    play = value[0]
    assert play["become"] is True
    tasks = play["tasks"]
    names = [task["name"] for task in tasks]
    assert names.index("Require unused credential binding destination") < names.index(
        "Materialize source-bound credential-context package"
    )
    assert names.index("Verify credential package checksums") < names.index(
        "Independently replay credential bundle adapter"
    )
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in text
    assert "credential_context_qualification_binding_cli" in text
    assert "credential_context_bundle_adapter_cli" in text
    assert "ambit_credential_binding_python_sha256" in text
    assert "ambit_credential_campaign_root" in text
    assert "ambit_credential_preservation_root" in text
    assert "credential_context_qualification_campaign.py" in text
    assert "production_evidence_preservation.py" in text
    assert "Transfer sealed credential package ownership" in text
    assert "Keep the credential package directory private" in text
    assert "sha256sum" in text
