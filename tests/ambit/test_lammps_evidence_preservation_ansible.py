from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/lammps_evidence_preservation_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_lammps_evidence_preservation_v01.sh"


def read(path: Path) -> str:
    assert path.is_file(), f"required LAMMPS preservation source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_playbook_replays_archives_and_replays_every_source_byte() -> None:
    source = read(PLAYBOOK)
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert play["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert "lammps-task-fixture" in source
    assert "lammps-mpi-runtime" in source
    assert "lammps-native-lifecycle" in source
    assert "lammps-portable-verification" in source
    assert "lammps-topology-fault" in source
    assert "lammps-recovery" in source
    assert "lammps-deterministic-controller" in source
    assert "lammps-controller-authority-negative" in source
    assert "lammps-controller-concurrency" in source
    assert "lammps-deterministic-controller-record" in source
    assert "lammps-agent-controller" in source
    assert "lammps-agent-controller-concurrency" in source
    assert "lammps-agent-controller-record" in source
    assert "lammps-agent-controller-interruption" in source
    assert "lammps-native-authority-source" in source
    assert "authority-nonstream-sources-qualified" in source
    assert "lammps-native-stream-canonicalization" in source
    assert "native-streams-canonicalized-binding-pending" in source
    assert "canonicalization-index.json" in source
    assert "lammps-native-rank-process-binding" in source
    assert "native-rank-processes-bound-applicability-pending" in source
    assert "rank-process-binding-index.json" in source
    assert "fixture-qualified-not-admitted" in source
    assert "interoperability-qualified-not-admitted" in source
    assert "native-lifecycle-qualified" in source
    assert "portable-verified" in source
    assert "fault-qualified-not-admitted" in source
    assert "recovery-qualified-not-admitted" in source
    assert "controller-qualified-not-admitted" in source
    assert "controller-authority-negative-qualified-not-admitted" in source
    assert "controller-concurrency-qualified-not-admitted" in source
    assert "agent-controller-transport-qualified-not-admitted" in source
    assert "agent-controller-interruption-qualified-not-admitted" in source
    assert "agent-controller-concurrency-qualified-not-admitted" in source
    assert "controller-result.json" in source
    assert "workflow-tool-journal.jsonl" in source
    assert "src.ambit.production_evidence_preservation_cli" in source
    assert "--check" in source
    assert "--strict" in source
    assert "Archive verified LAMMPS evidence without rewriting it" in source
    assert "Replay published preservation as evidence owner" in source
    assert "state: absent" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source


def test_launcher_uses_canonical_wrapper_and_exact_source_manifest() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 4 ]]' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    assert "source_manifest_sha256" in source
    assert "lammps-mpi-runtime" in source
    assert "lammps-native-lifecycle" in source
    assert "lammps-portable-verification" in source
    assert "runtime_zipapp_sha256" in source
    assert "lammps-deterministic-controller-qualification" in source
    assert "lammps-deterministic-controller-record" in source
    assert "-(nominal|fault|concurrency-[ab])-controller$" in source
    assert "lammps-agent-controller-qualification" in source
    assert "lammps-agent-controller-concurrency" in source
    assert "lammps-native-authority-source" in source
    assert "^lammps-native-authority-source-" in source
    assert "lammps-native-stream-canonicalization" in source
    assert "^lammps-native-stream-canonicalization-" in source
    assert "lammps-native-rank-process-binding" in source
    assert "^lammps-native-rank-process-binding-" in source
    assert "-(controller|concurrency-[ab]-controller)$" in source
    assert "-controller$" in source
    assert "ssh " not in source
