from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_runtime_identity_v01.yml"


def test_runtime_identity_launcher_pins_sources_runtime_and_controls() -> None:
    plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    play = plays[0]
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert play["become"] is True
    assert "white-lion-node3" in play["hosts"]
    assert "ambit_runtime_identity_process_manifest_sha256" in source
    assert "ambit_runtime_identity_apptainer_manifest_sha256" in source
    assert "ambit_runtime_identity_workflow_state_manifest_sha256" in source
    assert "ambit_runtime_identity_workflow_state_source" in source
    assert "ambit_runtime_identity_run_id" in source
    assert "ambit_runtime_identity_runtime_zipapp_sha256" in source
    assert "ambit_runtime_identity_control_sha256" in source
    assert "src.ambit.production_runtime_identity_package_cli" in source
    assert "PYTHONPATH" in source
    assert "chdir: /" in source


def test_runtime_identity_launcher_creates_then_independently_replays() -> None:
    plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    tasks = plays[0]["tasks"]
    names = [item["name"] for item in tasks]

    assert names.index("Materialize production runtime identity") < names.index(
        "Independently replay production runtime identity"
    )
    assert "Require matching runtime identity replay" in names
    assert "Require unused runtime identity destinations" in names


def test_runtime_identity_ownership_transfer_preserves_sealed_modes_and_replays_as_owner() -> None:
    plays = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    tasks = plays[0]["tasks"]
    names = [item["name"] for item in tasks]
    transfer = next(
        item
        for item in tasks
        if item["name"] == "Transfer runtime identity package ownership"
    )
    owner_replay = next(
        item
        for item in tasks
        if item["name"] == "Replay published runtime identity as evidence owner"
    )

    assert "mode" not in transfer["ansible.builtin.file"]
    assert transfer["ansible.builtin.file"]["recurse"] is True
    assert owner_replay["become_user"] == "{{ ambit_runtime_identity_owner }}"
    assert names.index("Transfer runtime identity package ownership") < names.index(
        "Replay published runtime identity as evidence owner"
    )
    assert names.index("Replay published runtime identity as evidence owner") < names.index(
        "Report verified production runtime identity"
    )
