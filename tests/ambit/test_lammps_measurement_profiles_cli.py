from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "src/ambit/lammps_measurement_profiles_cli.py"


def test_cli_exposes_agent_and_deterministic_profile_generation() -> None:
    text = CLI.read_text(encoding="utf-8")

    assert 'choices=("agent", "deterministic")' in text
    assert '"--deployment-profile"' in text
    assert '"--smoke-profile"' not in text
    assert '"--pki-profile"' not in text
    assert '"--pki-id"' not in text
    assert '"--expected-node"' not in text
    assert '"--gateway-sha256"' in text
    assert '"--normalizer-sha256"' in text
    assert '"--nodes"' in text
    assert '"--mpi-ranks"' in text
    assert '"--time-limit-seconds"' in text
    assert '"--initial-mpi-ranks"' not in text
    assert "prepare_lammps_measurement_profiles" in text

