from pathlib import Path

PLAYBOOK = Path(__file__).parents[2] / "deploy/ansible/apptainer_channel_qualification_binding_v01.yml"


def test_apptainer_binding_playbook_is_source_bound_and_independently_verified() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_apptainer_capture_root" in source
    assert "ambit_apptainer_binding_python_sha256" in source
    assert "not ambit_apptainer_binding_output.stat.exists" in source
    assert "src.ambit.apptainer_channel_qualification_binding_cli" in source
    assert "src.ambit.apptainer_channel_bundle_adapter_cli" in source
    for role in (
        "capture-materializer",
        "observation-schema",
        "observation-codec",
        "projection-validator",
        "projection-codec",
        "outcome-codec",
    ):
        assert f"--{role}" in source
    assert (
        source.index("Materialize source-bound")
        < source.index("Independently verify")
        < source.index("Transfer admitted")
    )
