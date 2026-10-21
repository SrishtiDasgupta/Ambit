from __future__ import annotations

from pathlib import Path


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "production_negative_slurm_fixture_v01.yml"
)


def test_fixture_launcher_is_single_node_source_bound_and_fail_closed() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "AMBIT_ANSIBLE_LIMIT" not in source
    assert "production_negative_slurm_fixture_cli" in source
    assert "ambit_negative_slurm_fixture_runtime_zipapp_sha256" in source
    assert "ambit_negative_slurm_fixture_generator_sha256" in source
    assert "ambit_negative_slurm_fixture_scontrol_sha256" in source
    assert "ambit_negative_slurm_fixture_sacct_sha256" in source
    assert "src.ambit.production_negative_slurm_fixture_cli" in source
    assert "terminal/workload-execution.json" in source
    assert "terminal/slurm-terminal-handoff.json" in source
    assert "state: absent" not in source
    assert "/usr/bin/rm" not in source


def test_fixture_launcher_freezes_all_four_cells_in_order() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")
    positions = [
        source.index("n01-delayed-terminal-accounting"),
        source.index("n02-exhausted-terminal-accounting"),
        source.index("n03-verified-empty-final-job"),
        source.index("n04-terminal-source-substitution"),
    ]

    assert positions == sorted(positions)
    assert "published-after-terminal-retry" in source
    assert "partial-terminal-accounting-not-observed" in source
    assert "consistent-with-empty-final-job" in source
    assert "creation-rejected-source-changed" in source
