from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.credential_context_linux import (
    CredentialContextLinuxError,
    capture_environment_credential_context,
)
from src.ambit.schemas.credential_context import (
    CredentialClass,
    CredentialExposure,
    CredentialSubjectIdentity,
)
from src.ambit.schemas.credential_context_configuration import (
    CredentialClassificationManifest,
    CredentialEnvironmentRule,
    CredentialContextConfigurationValidationError,
)
from src.ambit.storage.json_credential_context import (
    encode_credential_context_snapshot,
)
from src.ambit.storage.json_credential_context_configuration import (
    decode_credential_classification_manifest,
    encode_credential_classification_manifest,
)


_BOOT_ID = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"
_DIGEST = "a" * 64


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


def _subject(*, start_ticks: int = 4242) -> CredentialSubjectIdentity:
    return CredentialSubjectIdentity(
        boot_id=_BOOT_ID,
        tgid=1234,
        process_start_ticks=start_ticks,
        cgroup_id=700,
        observed_task_identity=f"linux-task-observation-sha256:{_DIGEST}",
    )


def _proc(tmp_path: Path, *, start_ticks: int = 4242) -> Path:
    proc = tmp_path / "proc"
    task = proc / "1234"
    task.mkdir(parents=True)
    suffix = ["S"] + ["0"] * 18 + [str(start_ticks)] + ["0"] * 5
    (task / "stat").write_text(f"1234 (worker with spaces) {' '.join(suffix)}\n")
    (task / "environ").write_bytes(
        b"PATH=/usr/bin\0AMBIT_SYNTHETIC_TOKEN=never-record-this-secret\0"
    )
    return proc


def test_classification_manifest_round_trips_canonically() -> None:
    value = _manifest()
    payload = encode_credential_classification_manifest(value)

    assert decode_credential_classification_manifest(payload) == value
    assert b"AMBIT_SYNTHETIC_TOKEN" in payload
    assert b"never-record-this-secret" not in payload


def test_manifest_rejects_unsafe_or_duplicate_environment_rules() -> None:
    with pytest.raises(CredentialContextConfigurationValidationError):
        CredentialEnvironmentRule(
            carrier_label="unsafe label",
            environment_name="TOKEN",
            credential_class=CredentialClass.SERVICE_TOKEN,
            exposure=CredentialExposure.INHERITED,
        )
    rule = _manifest().rules[0]
    with pytest.raises(CredentialContextConfigurationValidationError, match="duplicate"):
        CredentialClassificationManifest(rules=(rule, rule))


def test_linux_capture_emits_only_safe_annotation_metadata(tmp_path: Path) -> None:
    snapshot = capture_environment_credential_context(
        run_id="production-run-001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        snapshot_sequence=1,
        subject=_subject(),
        classification_manifest=_manifest(),
        source_process_stream_sha256="b" * 64,
        proc_root=_proc(tmp_path),
        utc_clock=lambda: datetime(2026, 10, 14, 13, 0, tzinfo=timezone.utc),
        monotonic_ns=lambda: 987654,
    )

    assert len(snapshot.annotations) == 1
    assert snapshot.annotations[0].carrier_label == "synthetic-service-token"
    payload = encode_credential_context_snapshot(snapshot)
    assert b"AMBIT_SYNTHETIC_TOKEN" not in payload
    assert b"never-record-this-secret" not in payload


def test_linux_capture_rejects_process_reuse_and_malformed_environment(
    tmp_path: Path,
) -> None:
    with pytest.raises(CredentialContextLinuxError, match="start identity"):
        capture_environment_credential_context(
            run_id="run",
            cluster_name="cluster",
            node_name="node",
            snapshot_sequence=1,
            subject=_subject(start_ticks=9999),
            classification_manifest=_manifest(),
            source_process_stream_sha256="b" * 64,
            proc_root=_proc(tmp_path),
        )

    proc = _proc(tmp_path / "second")
    (proc / "1234" / "environ").write_bytes(b"missing-separator\0")
    with pytest.raises(CredentialContextLinuxError, match="environment encoding"):
        capture_environment_credential_context(
            run_id="run",
            cluster_name="cluster",
            node_name="node",
            snapshot_sequence=1,
            subject=_subject(),
            classification_manifest=_manifest(),
            source_process_stream_sha256="b" * 64,
            proc_root=proc,
        )
