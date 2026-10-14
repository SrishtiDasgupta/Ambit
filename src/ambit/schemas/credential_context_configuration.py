"""Trusted, value-free classification rules for credential-context capture."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .credential_context import CredentialClass, CredentialExposure


CREDENTIAL_CLASSIFICATION_MANIFEST_SCHEMA_V01 = (
    "ambit.credential-classification-manifest/v0.1"
)
_LABEL = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_ENVIRONMENT_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


class CredentialContextConfigurationValidationError(ValueError):
    """Raised when trusted credential classification rules are unsafe."""


@dataclass(frozen=True)
class CredentialEnvironmentRule:
    carrier_label: str
    environment_name: str
    credential_class: CredentialClass
    exposure: CredentialExposure

    def __post_init__(self) -> None:
        if (
            not isinstance(self.carrier_label, str)
            or _LABEL.fullmatch(self.carrier_label) is None
        ):
            raise CredentialContextConfigurationValidationError(
                "carrier_label must be a declared safe label"
            )
        if (
            not isinstance(self.environment_name, str)
            or _ENVIRONMENT_NAME.fullmatch(self.environment_name) is None
        ):
            raise CredentialContextConfigurationValidationError(
                "environment_name is invalid"
            )
        if not isinstance(self.credential_class, CredentialClass):
            raise CredentialContextConfigurationValidationError(
                "credential_class is invalid"
            )
        if not isinstance(self.exposure, CredentialExposure):
            raise CredentialContextConfigurationValidationError("exposure is invalid")


@dataclass(frozen=True)
class CredentialClassificationManifest:
    rules: tuple[CredentialEnvironmentRule, ...]
    schema_version: str = CREDENTIAL_CLASSIFICATION_MANIFEST_SCHEMA_V01

    def __post_init__(self) -> None:
        if self.schema_version != CREDENTIAL_CLASSIFICATION_MANIFEST_SCHEMA_V01:
            raise CredentialContextConfigurationValidationError(
                "classification manifest schema is unsupported"
            )
        if (
            not isinstance(self.rules, tuple)
            or not self.rules
            or not all(isinstance(item, CredentialEnvironmentRule) for item in self.rules)
        ):
            raise CredentialContextConfigurationValidationError("rules are invalid")
        labels = [item.carrier_label for item in self.rules]
        names = [item.environment_name for item in self.rules]
        if len(labels) != len(set(labels)) or len(names) != len(set(names)):
            raise CredentialContextConfigurationValidationError(
                "classification rules contain duplicate labels or names"
            )
        object.__setattr__(
            self,
            "rules",
            tuple(sorted(self.rules, key=lambda item: item.carrier_label)),
        )

