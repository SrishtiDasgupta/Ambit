from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.credential_context_capture_run import (
    materialize_credential_context_capture,
)
from src.ambit.credential_context_qualification_campaign import (
    CredentialContextQualificationCampaignError,
    verify_credential_context_qualification_campaign,
)
from src.ambit.credential_context_qualification_campaign_cli import main
from src.ambit.schemas.credential_context import (
    CredentialClass,
    CredentialExposure,
    CredentialSubjectIdentity,
    derive_process_lifetime_identity,
)
from src.ambit.schemas.credential_context_configuration import (
    CredentialClassificationManifest,
    CredentialEnvironmentRule,
)
from src.ambit.storage.json_credential_context_configuration import (
    encode_credential_classification_manifest,
)


BOOT_ID = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"


def _subject(pid: int, ticks: int) -> CredentialSubjectIdentity:
    return CredentialSubjectIdentity(
        boot_id=BOOT_ID,
        tgid=pid,
        process_start_ticks=ticks,
        cgroup_id=700,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=BOOT_ID,
            tgid=pid,
            process_start_ticks=ticks,
        ),
    )


def _proc(root: Path, pid: int, ticks: int, environment: bytes) -> Path:
    proc = root / f"proc-{pid}"
    task = proc / str(pid)
    task.mkdir(parents=True)
    suffix = ["S"] + ["0"] * 18 + [str(ticks)] + ["0"] * 5
    (task / "stat").write_text(f"{pid} (worker) {' '.join(suffix)}\n")
    (task / "environ").write_bytes(environment)
    return proc


def _seal(root: Path) -> None:
    entries = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.relative_to(root).as_posix() != "SHA256SUMS"
    )
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.relative_to(root).as_posix()}\n"
            for path in entries
        ),
        encoding="ascii",
    )


def _campaign(tmp_path: Path) -> Path:
    root = tmp_path / "credential-context-qualification-001"
    root.mkdir()
    manifest = CredentialClassificationManifest(
        rules=(
            CredentialEnvironmentRule(
                carrier_label="synthetic-service-token",
                environment_name="AMBIT_SYNTHETIC_TOKEN",
                credential_class=CredentialClass.SERVICE_TOKEN,
                exposure=CredentialExposure.INHERITED,
            ),
        )
    )
    manifest_path = tmp_path / "classification.json"
    manifest_path.write_bytes(encode_credential_classification_manifest(manifest))
    for name, pid, ticks, environment, sequence in (
        ("present-r1", 1234, 4242, b"AMBIT_SYNTHETIC_TOKEN=secret\0", 1),
        ("empty-r1", 1235, 4243, b"PATH=/usr/bin\0", 2),
    ):
        materialize_credential_context_capture(
            run_id="credential-context-qualification-001",
            cluster_name="white-lion",
            node_name="white-lion-node3",
            snapshot_sequence=sequence,
            subject=_subject(pid, ticks),
            classification_manifest_path=manifest_path,
            destination=root / name,
            proc_root=_proc(tmp_path, pid, ticks, environment),
            utc_clock=lambda: datetime(2026, 10, 14, 15, 0, tzinfo=timezone.utc),
            monotonic_ns=lambda: 100,
        )
    _seal(root)
    return root


def test_campaign_verifier_replays_present_and_empty_cells(tmp_path: Path) -> None:
    root = _campaign(tmp_path)

    result = verify_credential_context_qualification_campaign(
        root, "credential-context-qualification-001"
    )

    assert result.node_name == "white-lion-node3"
    assert result.present_annotations == 1
    assert result.empty_annotations == 0
    assert len(result.manifest_sha256) == 64


def test_campaign_verifier_accepts_sealed_root_manifest_name_from_first_run(
    tmp_path: Path,
) -> None:
    root = _campaign(tmp_path)
    (root / "SHA256SUMS").rename(root / "SHA256SUMS.root")

    result = verify_credential_context_qualification_campaign(
        root, "credential-context-qualification-001"
    )

    assert result.present_annotations == 1


def test_campaign_verifier_rejects_extra_or_changed_evidence(tmp_path: Path) -> None:
    root = _campaign(tmp_path)
    (root / "extra").write_text("unsafe")
    with pytest.raises(CredentialContextQualificationCampaignError, match="manifest"):
        verify_credential_context_qualification_campaign(
            root, "credential-context-qualification-001"
        )

    (root / "extra").unlink()
    (root / "present-r1" / "credential-context.json").write_text("{}\n")
    with pytest.raises(CredentialContextQualificationCampaignError, match="manifest"):
        verify_credential_context_qualification_campaign(
            root, "credential-context-qualification-001"
        )


def test_campaign_verifier_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _campaign(tmp_path)

    assert main([str(root), "credential-context-qualification-001"]) == 0
    output = capsys.readouterr().out
    assert "verification=pass" in output
    assert "present_annotations=1" in output
