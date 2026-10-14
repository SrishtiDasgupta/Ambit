from pathlib import Path


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "network_channel_qualification_binding_v01.yml"
)
VERIFICATION_PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "network_channel_binding_verification_v01.yml"
)


def test_playbook_binds_all_network_evidence_and_sources_before_reporting() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "Network channel binding destination already exists" in source
    assert "src.ambit.network_channel_qualification_binding_cli" in source
    assert "src.ambit.network_channel_bundle_adapter_cli" in source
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
    adapt = source.index("Independently derive the qualified network channel plan")
    report = source.index("Print bounded network binding result")
    assert materialize < transfer < verify < adapt < report
    assert "sha256sum -c SHA256SUMS" in source
    assert "state: absent" not in source


def test_existing_binding_verifier_is_read_only_and_derives_the_plan() -> None:
    source = VERIFICATION_PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "sha256sum -c SHA256SUMS" in source
    assert "src.ambit.network_channel_bundle_adapter_cli" in source
    manifest = source.index("Reverify the existing network package manifest")
    adapt = source.index("Independently derive the qualified network channel plan")
    report = source.index("Print bounded network binding verification")
    assert manifest < adapt < report
    assert "changed_when: false" in source
    assert "state: absent" not in source
