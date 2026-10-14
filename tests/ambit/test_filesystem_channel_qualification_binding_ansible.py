from pathlib import Path


PLAYBOOK = (
    Path(__file__).parents[2]
    / "deploy"
    / "ansible"
    / "filesystem_channel_qualification_binding_v01.yml"
)


def test_playbook_binds_exact_sources_then_reverifies_before_reporting() -> None:
    source = PLAYBOOK.read_text(encoding="utf-8")

    assert "ansible_play_hosts_all | length == 1" in source
    assert "Filesystem channel binding destination already exists" in source
    assert "src.ambit.filesystem_channel_qualification_binding_cli" in source
    assert "--collector" in source
    assert "--bpf-object" in source
    assert "--abi-decoder" in source
    assert "--capture-finalizer" in source
    assert "--capture-materializer" in source
    assert "--jsonl-codec" in source
    assert "--outcome-codec" in source
    assert "--record-schema" in source
    assert "--runtime-coordinator" in source
    assert "--runtime-linux" in source
    assert "--campaign-verifier" in source
    assert "--cell-validator" in source
    assert "--qualification-schema" in source
    assert "--qualification-codec" in source
    assert "PYTHONDONTWRITEBYTECODE" in source
    materialize = source.index("Materialize the source-bound filesystem channel package")
    transfer = source.index("Transfer sealed package ownership to the researcher")
    verify = source.index("Reverify the published package manifest")
    report = source.index("Print bounded binding result")
    assert materialize < transfer < verify < report
    assert "sha256sum -c SHA256SUMS" in source
    assert "state: absent" not in source
