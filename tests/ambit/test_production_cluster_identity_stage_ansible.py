from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_cluster_identity_stage_v01.yml"


def test_cluster_identity_is_pre_staged_not_campaign_scoped() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "Stage persistent node identities" in text
    assert "Stage persistent coordinator identity" in text
    assert "/var/lib/ambit/identity/{{ ambit_cluster_identity_id }}" in text
    assert "force: false" in text
    assert "groups[ambit_cluster_identity_compute_group | default('compute')] | sort" in text
    assert "ambit_cluster_identity_nodes.keys() | list | sort" in text
    assert "campaign" not in text.lower()
    assert "run_id" not in text
    assert "job_id" not in text
    assert not re.search(r"white-lion-node[0-9]+", text)


def test_private_keys_are_isolated_by_role() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")
    assert "nodes/{{ inventory_hostname }}.key" in text
    assert "mode: \"0400\"" in text
    assert "coordinator/coordinator.key" in text
    assert "hosts: login" in text
    assert "/ca/ca.key" not in text
