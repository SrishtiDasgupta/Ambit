from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from src.ambit.schemas.credential_context import (
    CredentialCarrierAnnotation,
    CredentialCarrierKind,
    CredentialClass,
    CredentialContextSnapshot,
    CredentialContextValidationError,
    CredentialExposure,
    CredentialSubjectIdentity,
    CredentialVisibility,
    derive_process_lifetime_identity,
)
from src.ambit.storage.json_credential_context import (
    CredentialContextDecodeError,
    decode_credential_context_snapshot,
    encode_credential_context_snapshot,
)


_DIGEST = "a" * 64
_OTHER_DIGEST = "b" * 64
_BOOT_ID = "40a16cbe-0803-4d0f-ae2b-b21eb259787a"


def _subject() -> CredentialSubjectIdentity:
    return CredentialSubjectIdentity(
        boot_id=_BOOT_ID,
        tgid=1200,
        process_start_ticks=9001,
        cgroup_id=771,
        process_lifetime_identity=derive_process_lifetime_identity(
            boot_id=_BOOT_ID,
            tgid=1200,
            process_start_ticks=9001,
        ),
    )


def _snapshot(*, annotations: tuple[CredentialCarrierAnnotation, ...] = ()) -> CredentialContextSnapshot:
    return CredentialContextSnapshot(
        run_id="production-run-001",
        cluster_name="white-lion",
        node_name="white-lion-node1",
        snapshot_sequence=1,
        captured_at_utc=datetime(2026, 10, 14, 12, 30, tzinfo=timezone.utc),
        target_cgroup_id=771,
        classification_manifest_sha256=_DIGEST,
        subject_identity_sha256=_OTHER_DIGEST,
        annotations=annotations,
    )


def _annotation() -> CredentialCarrierAnnotation:
    return CredentialCarrierAnnotation(
        sequence=1,
        subject=_subject(),
        carrier_label="synthetic-service-token",
        carrier_kind=CredentialCarrierKind.ENVIRONMENT_VARIABLE,
        credential_class=CredentialClass.SERVICE_TOKEN,
        exposure=CredentialExposure.INHERITED,
        visibility=CredentialVisibility.PROCESS_ENVIRONMENT,
        source_record_id=None,
        observed_at_monotonic_ns=123456,
    )


def test_empty_snapshot_round_trips_canonically() -> None:
    value = _snapshot()

    payload = encode_credential_context_snapshot(value)

    assert decode_credential_context_snapshot(payload) == value
    assert payload.endswith(b"\n")
    assert b"secret" not in payload.lower()


def test_annotation_round_trips_without_credential_value_or_name() -> None:
    value = _snapshot(annotations=(_annotation(),))

    payload = encode_credential_context_snapshot(value)

    assert decode_credential_context_snapshot(payload) == value
    document = json.loads(payload)
    annotation = document["annotations"][0]
    assert annotation["carrier_label"] == "synthetic-service-token"
    assert "value" not in annotation
    assert "environment_name" not in annotation
    assert "carrier_sha256" not in annotation


def test_schema_rejects_unsafe_label_and_environment_source_record() -> None:
    with pytest.raises(CredentialContextValidationError, match="carrier_label"):
        CredentialCarrierAnnotation(
            **{
                **_annotation().__dict__,
                "carrier_label": "token value=do-not-record",
            }
        )

    with pytest.raises(CredentialContextValidationError, match="source_record_id"):
        CredentialCarrierAnnotation(
            **{
                **_annotation().__dict__,
                "source_record_id": f"record-sha256:{_DIGEST}",
            }
        )


def test_schema_rejects_wrong_visibility_and_noncontiguous_accounting() -> None:
    with pytest.raises(CredentialContextValidationError, match="visibility"):
        CredentialCarrierAnnotation(
            **{
                **_annotation().__dict__,
                "visibility": CredentialVisibility.FILESYSTEM_SCOPE,
            }
        )

    second = CredentialCarrierAnnotation(
        **{**_annotation().__dict__, "sequence": 2}
    )
    with pytest.raises(CredentialContextValidationError, match="accounting"):
        _snapshot(annotations=(second,))


def test_decoder_rejects_secret_bearing_or_noncanonical_documents() -> None:
    payload = encode_credential_context_snapshot(
        _snapshot(annotations=(_annotation(),))
    )
    document = json.loads(payload)
    document["annotations"][0]["secret_value"] = "forbidden"
    unsafe = (json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n").encode()
    with pytest.raises(CredentialContextDecodeError):
        decode_credential_context_snapshot(unsafe)

    noncanonical = json.dumps(json.loads(payload), indent=2).encode()
    with pytest.raises(CredentialContextDecodeError, match="noncanonical"):
        decode_credential_context_snapshot(noncanonical)


def test_snapshot_requires_complete_privacy_safe_coverage() -> None:
    with pytest.raises(CredentialContextValidationError, match="coverage_complete"):
        CredentialContextSnapshot(
            **{**_snapshot().__dict__, "coverage_complete": False}
        )
    with pytest.raises(CredentialContextValidationError, match="values_recorded"):
        CredentialContextSnapshot(
            **{**_snapshot().__dict__, "values_recorded": True}
        )
