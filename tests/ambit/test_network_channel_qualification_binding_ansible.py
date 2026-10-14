from pathlib import Path


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "network_channel_qualification_binding_v01.yml"
)


def test_playbook_binds_all_network_evidence_and_sources_before_reporting() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "Network channel binding destination already exists" in source
    assert "src.ambit.network_channel_qualification_binding_cli" in source
    for option in (
        "--repository-root",
        "--lifecycle-collector",
        "--lifecycle-bpf",
        "--connect-collector",
        "--connect-bpf",
        "--dns-collector",
        "--dns-bpf",
    ):
        assert option in source
    assert "PYTHONDONTWRITEBYTECODE" in source
    materialize = source.index("Materialize the source-bound network channel package")
    transfer = source.index("Transfer sealed network package ownership")
    verify = source.index("Reverify the published network package manifest")
    report = source.index("Print bounded network binding result")
    assert materialize < transfer < verify < report
    assert "sha256sum -c SHA256SUMS" in source
    assert "state: absent" not in source
