from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.credential_context_capture_run import (
    CredentialContextCaptureRunError,
    materialize_credential_context_capture,
    verify_credential_context_capture,
)
from src.ambit.credential_context_capture_cli import main as capture_main
from src.ambit.credential_context_capture_verify_cli import main as verify_main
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


_BOOT_ID = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"


def _subject() -> CredentialSubjectIdentity:
    return CredentialSubjectIdentity(
        boot_id=_BOOT_ID,
        tgid=1234,
        process_start_ticks=4242,
        cgroup_id=700,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=_BOOT_ID,
            tgid=1234,
            process_start_ticks=4242,
        ),
    )


def _manifest() -> CredentialClassificationManifest:
    return CredentialClassificationManifest(
        rules=(
            CredentialEnvironmentRule(
                carrier_label="synthetic-service-token",
                environment_name="AMBIT_SYNTHETIC_TOKEN",
                credential_class=CredentialClass.SERVICE_TOKEN,
                exposure=CredentialExposure.INHERITED,
            ),
        )
    )


def _proc(tmp_path: Path) -> Path:
    proc = tmp_path / "proc"
    task = proc / "1234"
    task.mkdir(parents=True)
    suffix = ["S"] + ["0"] * 18 + ["4242"] + ["0"] * 5
    (task / "stat").write_text(f"1234 (worker) {' '.join(suffix)}\n")
    (task / "environ").write_bytes(
        b"AMBIT_SYNTHETIC_TOKEN=never-record-this-secret\0"
    )
    (task / "cgroup").write_text("0::/ambit/subject\n")
    boot = proc / "sys" / "kernel" / "random"
    boot.mkdir(parents=True)
    (boot / "boot_id").write_text(f"{_BOOT_ID}\n")
    return proc


def test_materializes_and_independently_verifies_capture(tmp_path: Path) -> None:
    manifest_path = tmp_path / "classification.json"
    manifest_path.write_bytes(encode_credential_classification_manifest(_manifest()))
    destination = tmp_path / "capture"

    result = materialize_credential_context_capture(
        run_id="credential-qualification-001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        snapshot_sequence=1,
        subject=_subject(),
        classification_manifest_path=manifest_path,
        destination=destination,
        proc_root=_proc(tmp_path),
        utc_clock=lambda: datetime(2026, 10, 14, 14, 0, tzinfo=timezone.utc),
        monotonic_ns=lambda: 123456,
    )

    verified = verify_credential_context_capture(destination)
    assert verified.snapshot == result.snapshot
    assert verified.outcome == result.outcome
    assert verified.outcome.observed_records == 1
    assert b"never-record-this-secret" not in b"".join(
        path.read_bytes() for path in destination.iterdir()
    )
    assert b"AMBIT_SYNTHETIC_TOKEN" not in (
        destination / "credential-context.json"
    ).read_bytes()


def test_capture_refuses_reuse_and_verifier_rejects_tampering(tmp_path: Path) -> None:
    manifest_path = tmp_path / "classification.json"
    manifest_path.write_bytes(encode_credential_classification_manifest(_manifest()))
    destination = tmp_path / "capture"
    arguments = dict(
        run_id="credential-qualification-001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        snapshot_sequence=1,
        subject=_subject(),
        classification_manifest_path=manifest_path,
        destination=destination,
        proc_root=_proc(tmp_path),
    )
    materialize_credential_context_capture(**arguments)
    with pytest.raises(FileExistsError):
        materialize_credential_context_capture(**arguments)

    (destination / "credential-context.json").write_text("{}\n")
    with pytest.raises(CredentialContextCaptureRunError, match="manifest"):
        verify_credential_context_capture(destination)


def test_capture_and_verifier_clis(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    manifest_path = tmp_path / "classification.json"
    manifest_path.write_bytes(encode_credential_classification_manifest(_manifest()))
    destination = tmp_path / "capture"
    proc = _proc(tmp_path)
    cgroup_root = tmp_path / "cgroup"
    (cgroup_root / "ambit" / "subject").mkdir(parents=True)

    assert capture_main(
        [
            str(manifest_path),
            str(destination),
            "--run-id", "credential-qualification-001",
            "--cluster-name", "white-lion",
            "--node-name", "white-lion-node1",
            "--pid", "1234",
            "--proc-root", str(proc),
            "--cgroup-root", str(cgroup_root),
        ]
    ) == 0
    assert "annotations=1" in capsys.readouterr().out
    assert verify_main([str(destination)]) == 0
    assert "verification=pass" in capsys.readouterr().out
