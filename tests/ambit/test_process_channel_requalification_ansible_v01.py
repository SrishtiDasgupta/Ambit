from pathlib import Path

import yaml


PLAYBOOK = Path("deploy/ansible/process_channel_requalification_v01.yml")


def test_process_requalification_freezes_design_before_privileged_execution() -> None:
    value = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    play = value[0]
    assert play["become"] is True
    names = [task["name"] for task in play["tasks"]]
    assert names.index("Freeze the source-bound Phase-B design") < names.index(
        "Execute the complete production Phase-B campaign"
    )
    assert names.index("Execute the complete production Phase-B campaign") < names.index(
        "Analyze the sealed production Phase-B campaign"
    )
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "process_sensor_boundary_campaign_cli" in text
    assert "process_sensor_boundary_execute_cli" in text
    assert "process_sensor_boundary_analysis_cli" in text
    assert "--confirm-boundary-run" in text
    assert "async: 1800" in text
    assert "poll: 5" in text
    assert "checksum_algorithm: sha256" in text
    assert "ambit_process_requalification_bpf_sha256" in text
