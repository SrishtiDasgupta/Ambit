from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_native_federation_launcher_pins_sources_and_replays_before_publication() -> None:
    source = (ROOT / "deploy/ansible/lammps_native_observation_federation_v01.yml").read_text()
    assert "become_user: root" in source
    assert "ansible_play_hosts_all | length == 1" in source
    assert "item.stat.checksum == item.item.sha256" in source
    assert "--execution-manifest-sha256" in source
    assert "--resource-policy-manifest-sha256" in source
    assert "--scheduler-normalizer-sha256" in source
    assert "PYTHONPATH:" in source
    assert source.count("poll: 15") == 2
    assert source.index("Independently replay source federation") < source.index("Publish replayed federation directory")
    assert "stream-integrity-only" in source
    assert "--no-clobber" in source
    assert "sha256sum" in source
    assert "runtime-binding.json" in source
    assert "--replay-workers" in source
    assert "ambit_federation_replay_workers: 2" in source
    assert "rm " not in source
