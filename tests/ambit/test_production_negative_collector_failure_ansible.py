from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_negative_collector_failure_v01.yml"


def test_n07_launcher_reuses_exact_lifecycle_and_replays_both_owners() -> None:
    documents = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    preflight, imported, replay = documents
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert preflight["become"] is True and replay["become"] is True
    assert imported["import_playbook"] == "production_seven_channel_qualification_v01.yml"
    assert imported["vars"]["ambit_p7_execution_prefix"][-1] == "src.ambit.production_negative_collector_failure_qualification_linux_cli"
    tasks = {task["name"]: task for task in replay["tasks"]}
    assert "Replay N07 package as root" in tasks
    assert tasks["Replay N07 package as evidence owner"]["become_user"] == "{{ ambit_n07_owner }}"
    assert "n07-collector-terminal-failure" in source
    assert "trace-unqualified-independent-finalization" in source
    assert "state: absent" not in source
    assert "force: true" not in source
    assert "ansible.builtin.shell:" not in source
