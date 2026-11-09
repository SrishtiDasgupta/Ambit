from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy/ansible/production_native_authority_binding_input_v01.yml"
)
WRAPPER = (
    ROOT
    / "deploy/ansible/run_production_native_authority_binding_input_v01.sh"
)


def test_native_binding_input_playbook_is_single_node_and_source_bound() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "white-lion-node3" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "ambit_native_binding_input_expected_host" in source
    assert "binding-plan-sha256" in source
    assert "native-run-plan-sha256" in source
    assert "native-run-binding-sha256" in source
    assert "native-identity-evidence-sha256" in source
    assert "runtime-implementation-sha256" in source
    assert "producer-implementation-sha256" in source
    assert "run-binding-source-artifact-id" in source
    assert "run-binding-trust-domain" in source
    assert "run-binding-address-trust-domain" in source
    assert "trusted-native-binding-inputs-complete" in source
    assert "ambit_native_binding_input_expected_binding_names" in source
    assert "verification == 'pass'" in source
    assert "state: directory" in source
    assert "recurse: true" in source


def test_native_binding_input_launcher_uses_only_white_lion_wrapper() -> None:
    source = WRAPPER.read_text(encoding="utf-8")

    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "run_white_lion_ansible.sh" in source
    assert "ansible-playbook" not in source
    assert "production_native_authority_binding_input_v01.yml" in source
    assert "regular non-symlink file" in source
    assert "tee" in source
