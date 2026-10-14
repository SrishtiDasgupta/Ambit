"""Canonical JSON for trusted credential classification manifests."""

from __future__ import annotations

import hashlib
import json

from ..schemas.credential_context import CredentialClass, CredentialExposure
from ..schemas.credential_context_configuration import (
    CREDENTIAL_CLASSIFICATION_MANIFEST_SCHEMA_V01,
    CredentialClassificationManifest,
    CredentialContextConfigurationValidationError,
    CredentialEnvironmentRule,
)


class CredentialClassificationManifestDecodeError(ValueError):
    """Raised when a classification manifest is invalid or noncanonical."""


def encode_credential_classification_manifest(
    value: CredentialClassificationManifest,
) -> bytes:
    if not isinstance(value, CredentialClassificationManifest):
        raise TypeError("value must be CredentialClassificationManifest")
    return (
        json.dumps(
            {
                "schema_version": value.schema_version,
                "rules": [
                    {
                        "carrier_label": item.carrier_label,
                        "environment_name": item.environment_name,
                        "credential_class": item.credential_class.value,
                        "exposure": item.exposure.value,
                    }
                    for item in value.rules
                ],
            },
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def credential_classification_manifest_sha256(
    value: CredentialClassificationManifest,
) -> str:
    return hashlib.sha256(encode_credential_classification_manifest(value)).hexdigest()


def decode_credential_classification_manifest(
    payload: bytes,
) -> CredentialClassificationManifest:
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    try:
        root = json.loads(payload)
        if (
            not isinstance(root, dict)
            or set(root) != {"schema_version", "rules"}
            or root["schema_version"]
            != CREDENTIAL_CLASSIFICATION_MANIFEST_SCHEMA_V01
            or not isinstance(root["rules"], list)
        ):
            raise ValueError("root")
        rules = []
        for raw in root["rules"]:
            if not isinstance(raw, dict) or set(raw) != {
                "carrier_label",
                "environment_name",
                "credential_class",
                "exposure",
            }:
                raise ValueError("rule")
            rules.append(
                CredentialEnvironmentRule(
                    carrier_label=raw["carrier_label"],
                    environment_name=raw["environment_name"],
                    credential_class=CredentialClass(raw["credential_class"]),
                    exposure=CredentialExposure(raw["exposure"]),
                )
            )
        result = CredentialClassificationManifest(
            rules=tuple(rules),
            schema_version=root["schema_version"],
        )
    except (
        KeyError,
        TypeError,
        ValueError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        CredentialContextConfigurationValidationError,
    ) as exc:
        raise CredentialClassificationManifestDecodeError(
            "credential classification manifest is invalid"
        ) from exc
    if encode_credential_classification_manifest(result) != payload:
        raise CredentialClassificationManifestDecodeError(
            "credential classification manifest is noncanonical"
        )
    return result

