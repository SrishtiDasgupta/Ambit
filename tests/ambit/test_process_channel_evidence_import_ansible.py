from pathlib import Path

import yaml


PLAYBOOK = Path("deploy/ansible/process_channel_evidence_import_v01.yml")


def test_process_evidence_import_is_fail_closed_and_non_overwriting() -> None:
    value = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    play = value[0]
    assert play["become"] is True
    names = [task["name"] for task in play["tasks"]]
    assert names.index("Require unused process evidence import destination") < names.index(
        "Restore the source-bound process qualification evidence"
    )
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "process_channel_evidence_import_cli" in text
    assert "process_channel_qualification_binding_cli" not in text
    assert "ambit_process_import_source" in text
    assert "ambit_process_import_destination" in text
