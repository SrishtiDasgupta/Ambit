from pathlib import Path

import yaml


PLAYBOOK = Path("deploy/ansible/process_channel_qualification_binding_v01.yml")


def test_process_binding_playbook_is_strict_and_replays_adapter() -> None:
    value = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    tasks = value[0]["tasks"]
    names = [task["name"] for task in tasks]
    assert names.index("Require unused process binding destination") < names.index(
        "Materialize source-bound process channel package"
    )
    assert names.index("Verify package checksums") < names.index(
        "Independently replay process bundle adapter"
    )
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "process_channel_qualification_binding_cli" in text
    assert "process_channel_bundle_adapter_cli" in text
    assert "sha256sum" in text
