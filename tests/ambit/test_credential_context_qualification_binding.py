from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.credential_context_bundle_adapter import (
    CredentialContextBundleAdapterError,
    load_qualified_credential_context_channel,
)
from src.ambit.credential_context_qualification_binding import (
    CredentialContextImplementationSources,
    CredentialContextQualificationBindingError,
    CredentialContextValidatorSources,
    materialize_credential_context_qualification_binding,
)
from src.ambit.credential_context_bundle_adapter_cli import main as adapter_main
from src.ambit.credential_context_qualification_binding_cli import (
    main as binding_main,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.production_evidence_preservation import (
    PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01,
)
from tests.ambit.test_credential_context_qualification_campaign import _campaign


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _preservation(tmp_path: Path, campaign: Path) -> Path:
    root = tmp_path / "preservation"
    root.mkdir()
    archive = root / f"{campaign.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(campaign, arcname=campaign.name)
    source_manifest = next(
        path for path in (campaign / "SHA256SUMS", campaign / "SHA256SUMS.root")
        if path.exists()
    )
    provenance = _canonical(
        {
            "archive_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "evidence_kind": "credential-context-qualification",
            "node_name": "white-lion-node3",
            "python_sha256": "a" * 64,
            "run_id": campaign.name,
            "schema_version": PRODUCTION_EVIDENCE_PRESERVATION_SCHEMA_V01,
            "source_manifest_sha256": hashlib.sha256(
                source_manifest.read_bytes()
            ).hexdigest(),
            "verifier_sha256": "b" * 64,
        }
    )
    (root / "provenance.json").write_bytes(provenance)
    artifacts = sorted((archive, root / "provenance.json"), key=lambda path: path.name)
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.name}\n"
            for path in artifacts
        )
    )
    return root


def _components(tmp_path: Path):
    root = tmp_path / "components"
    root.mkdir()
    roles = {
        role: root / role
        for role in (
            "capture-materializer",
            "classification-codec",
            "classification-schema",
            "linux-capture",
            "outcome-codec",
            "outcome-mapper",
            "snapshot-codec",
            "snapshot-schema",
            "campaign-verifier",
            "preservation-verifier",
        )
    }
    for role, path in roles.items():
        path.write_text(f"component:{role}\n")
    return (
        CredentialContextImplementationSources(
            capture_materializer=roles["capture-materializer"],
            classification_codec=roles["classification-codec"],
            classification_schema=roles["classification-schema"],
            linux_capture=roles["linux-capture"],
            outcome_codec=roles["outcome-codec"],
            outcome_mapper=roles["outcome-mapper"],
            snapshot_codec=roles["snapshot-codec"],
            snapshot_schema=roles["snapshot-schema"],
        ),
        CredentialContextValidatorSources(
            campaign_verifier=roles["campaign-verifier"],
            preservation_verifier=roles["preservation-verifier"],
        ),
    )


def _inputs(tmp_path: Path):
    campaign = _campaign(tmp_path)
    preservation = _preservation(tmp_path, campaign)
    implementation, validator = _components(tmp_path)
    return campaign, preservation, implementation, validator


def test_materializes_and_loads_source_bound_credential_channel(tmp_path: Path) -> None:
    campaign, preservation, implementation, validator = _inputs(tmp_path)
    destination = tmp_path / "binding"

    result = materialize_credential_context_qualification_binding(
        campaign_root=campaign,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )
    qualified = load_qualified_credential_context_channel(binding_root=destination)

    assert result.binding.channel is SensorChannel.CREDENTIAL_CONTEXT
    assert result.binding.qualified
    assert qualified.plan.channel is SensorChannel.CREDENTIAL_CONTEXT
    assert qualified.qualification_run_id == campaign.name


def test_binding_rejects_preservation_or_component_substitution(tmp_path: Path) -> None:
    campaign, preservation, implementation, validator = _inputs(tmp_path)
    (preservation / "provenance.json").write_text("{}\n")
    with pytest.raises(CredentialContextQualificationBindingError):
        materialize_credential_context_qualification_binding(
            campaign_root=campaign,
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "bad-preservation",
        )

    other = tmp_path / "other"
    other.mkdir()
    campaign, preservation, implementation, validator = _inputs(other)
    implementation.linux_capture.unlink()
    implementation.linux_capture.symlink_to(implementation.snapshot_schema)
    with pytest.raises(CredentialContextQualificationBindingError):
        materialize_credential_context_qualification_binding(
            campaign_root=campaign,
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "bad-component",
        )


def test_adapter_rejects_manifest_consistent_source_tampering(tmp_path: Path) -> None:
    campaign, preservation, implementation, validator = _inputs(tmp_path)
    destination = tmp_path / "binding"
    materialize_credential_context_qualification_binding(
        campaign_root=campaign,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=destination,
    )
    source_path = destination / "credential-channel-qualification-source.json"
    source = json.loads(source_path.read_bytes())
    source["present_annotations"] = 2
    source_path.write_bytes(_canonical(source))
    payloads = {
        path.name: path.read_bytes()
        for path in destination.iterdir()
        if path.name != "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(payloads[name]).hexdigest()}  {name}\n"
            for name in sorted(payloads)
        )
    )

    with pytest.raises(CredentialContextBundleAdapterError):
        load_qualified_credential_context_channel(binding_root=destination)


def test_binding_and_adapter_clis_replay_the_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    campaign, preservation, implementation, validator = _inputs(tmp_path)
    destination = tmp_path / "binding"
    assert binding_main(
        [
            str(campaign),
            str(preservation),
            str(destination),
            "--capture-materializer",
            str(implementation.capture_materializer),
            "--classification-codec",
            str(implementation.classification_codec),
            "--classification-schema",
            str(implementation.classification_schema),
            "--linux-capture",
            str(implementation.linux_capture),
            "--outcome-codec",
            str(implementation.outcome_codec),
            "--outcome-mapper",
            str(implementation.outcome_mapper),
            "--snapshot-codec",
            str(implementation.snapshot_codec),
            "--snapshot-schema",
            str(implementation.snapshot_schema),
            "--campaign-verifier",
            str(validator.campaign_verifier),
            "--preservation-verifier",
            str(validator.preservation_verifier),
        ]
    ) == 0
    materialization = json.loads(capsys.readouterr().out)
    assert materialization["channel"] == "credential-context"

    assert adapter_main([str(destination)]) == 0
    verification = json.loads(capsys.readouterr().out)
    assert verification["verification"] == "pass"
    assert verification["qualification_run_id"] == campaign.name
