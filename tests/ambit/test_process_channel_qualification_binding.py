from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path

import pytest

from src.ambit.process_channel_qualification_binding import (
    ProcessChannelImplementationSources,
    ProcessChannelQualificationBindingError,
    ProcessChannelValidatorSources,
    materialize_process_channel_qualification_binding,
)
from src.ambit.process_channel_bundle_adapter import (
    PROCESS_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
    ProcessChannelBundleAdapterError,
    load_qualified_process_channel,
)
from src.ambit.process_channel_bundle_adapter_cli import main as verify_main
from src.ambit.process_channel_qualification_binding_cli import main as bind_main
from src.ambit.process_channel_preservation import write_process_campaign_manifest
from src.ambit.process_sensor_boundary_analysis import (
    analyze_process_boundary_campaign,
    write_process_boundary_analysis,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_process_sensor_calibration import (
    read_calibration_provenance,
)
from tests.ambit.test_process_sensor_boundary_analysis import make_campaign


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(root: Path):
    root.mkdir()
    paths = {}
    for name in (
        "collector", "bpf-object", "record-schema", "jsonl-codec",
        "capture-materializer", "runtime-coordinator", "runtime-linux",
        "outcome-codec",
        "boundary-analyzer", "boundary-validator", "calibration-codec",
        "campaign-codec",
    ):
        paths[name] = root / name
        paths[name].write_text(f"component:{name}\n", encoding="ascii")
    return (
        ProcessChannelImplementationSources(
            collector=paths["collector"],
            bpf_object=paths["bpf-object"],
            record_schema=paths["record-schema"],
            jsonl_codec=paths["jsonl-codec"],
            capture_materializer=paths["capture-materializer"],
            runtime_coordinator=paths["runtime-coordinator"],
            runtime_linux=paths["runtime-linux"],
            outcome_codec=paths["outcome-codec"],
        ),
        ProcessChannelValidatorSources(
            boundary_analyzer=paths["boundary-analyzer"],
            boundary_validator=paths["boundary-validator"],
            calibration_codec=paths["calibration-codec"],
            campaign_codec=paths["campaign-codec"],
        ),
    )


def _qualified_inputs(tmp_path: Path):
    implementation, validator = _sources(tmp_path / "sources")
    campaign = make_campaign(tmp_path)
    collector_sha = _digest(implementation.collector)
    bpf_sha = _digest(implementation.bpf_object)
    for run in (campaign / "runs").iterdir():
        provenance = {
            "schema_version": "ambit.process-sensor-calibration-provenance/v0.1",
            "run_id": run.name,
            "captured_at_utc": "2026-01-01T00:00:00Z",
            "cluster_name": "white-lion",
            "node_name": "white-lion-node3",
            "boot_id": "11111111-2222-4333-8444-555555555555",
            "kernel_release": "5.15.0-194-generic",
            "kernel_btf_sha256": "1" * 64,
            "collector_sha256": collector_sha,
            "bpf_object_sha256": bpf_sha,
            "workload_sha256": "2" * 64,
            "target_cgroup_path": "/ambit/target",
            "target_cgroup_id": 41,
            "workload_cgroup_path": "/ambit/target/workload",
            "workload_cgroup_id": 42,
            "requested_workload_cpu": 0,
            "requested_collector_cpu": 1,
            "actual_workload_affinity": [0],
            "actual_collector_affinity": [1],
        }
        path = run / "raw/provenance.json"
        path.write_text(
            json.dumps(provenance, sort_keys=True, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        assert read_calibration_provenance(path).run_id == run.name
    analysis = tmp_path / "boundary-analysis.json"
    write_process_boundary_analysis(
        analysis, analyze_process_boundary_campaign(campaign)
    )
    preservation = tmp_path / "preservation"
    preservation.mkdir()
    campaign_manifest = preservation / "campaign-SHA256SUMS"
    write_process_campaign_manifest(campaign, campaign_manifest)
    archived_analysis = preservation / "boundary-analysis.json"
    archived_analysis.write_bytes(analysis.read_bytes())
    archive = preservation / f"{campaign.name}.tar.gz"
    with tarfile.open(archive, "w:gz") as stream:
        stream.add(campaign, arcname=campaign.name)
    provenance = preservation / "provenance.txt"
    provenance.write_text(
        "schema=ambit.process-channel-preservation/v0.1\n"
        f"run_id={campaign.name}\n"
        "node=white-lion-node3\n"
        f"campaign_manifest_sha256={_digest(campaign_manifest)}\n"
        f"analysis_sha256={_digest(archived_analysis)}\n"
        f"archive_sha256={_digest(archive)}\n"
        f"python_sha256={'a' * 64}\n",
        encoding="ascii",
    )
    covered = sorted((archive, archived_analysis, campaign_manifest, provenance))
    (preservation / "SHA256SUMS").write_text(
        "".join(f"{_digest(path)}  ./{path.name}\n" for path in covered),
        encoding="ascii",
    )
    return campaign, analysis, preservation, implementation, validator


def test_materializes_source_bound_process_channel(tmp_path: Path) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(tmp_path)
    result = materialize_process_channel_qualification_binding(
        campaign_root=campaign,
        analysis_path=analysis,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=tmp_path / "binding",
    )

    assert result.binding.channel is SensorChannel.PROCESS_LIFECYCLE
    assert result.binding.qualified
    assert result.binding.failure_codes == ()
    source = json.loads(result.source_evidence_path.read_bytes())
    assert source["schema_version"] == "ambit.process-channel-qualification-source/v0.2"
    assert source["runs"] == 180
    assert source["selected_setting"] == {
        "drain_interval_microseconds": 100_000,
        "ring_capacity_bytes": 262_144,
    }
    assert source["collector_sha256"] == _digest(implementation.collector)
    assert source["bpf_object_sha256"] == _digest(implementation.bpf_object)
    assert source["preservation_archive_sha256"] == _digest(
        preservation / f"{campaign.name}.tar.gz"
    )
    assert source["preservation_manifest_sha256"] == _digest(
        preservation / "SHA256SUMS"
    )
    implementation_manifest = json.loads(result.implementation_path.read_bytes())
    assert implementation_manifest["schema_version"] == (
        "ambit.process-channel-implementation/v0.2"
    )
    assert {item["role"] for item in implementation_manifest["components"]} == {
        "bpf-object",
        "capture-materializer",
        "collector",
        "jsonl-codec",
        "outcome-codec",
        "record-schema",
        "runtime-coordinator",
        "runtime-linux",
    }

    qualified = load_qualified_process_channel(binding_root=tmp_path / "binding")
    assert qualified.plan.channel is SensorChannel.PROCESS_LIFECYCLE
    assert (
        qualified.plan.evidence_artifact_ids
        == PROCESS_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
    )
    assert qualified.qualification_run_id == source["campaign_id"]


def test_rejects_analysis_or_native_artifact_substitution(tmp_path: Path) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(tmp_path)
    analysis.write_bytes(analysis.read_bytes().replace(b'"runs":[', b'"runs": [', 1))
    with pytest.raises(ProcessChannelQualificationBindingError):
        materialize_process_channel_qualification_binding(
            campaign_root=campaign,
            analysis_path=analysis,
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "bad-analysis",
        )

    write_process_boundary_analysis(
        tmp_path / "analysis-2.json", analyze_process_boundary_campaign(campaign)
    )
    implementation.collector.write_text("substituted\n", encoding="ascii")
    with pytest.raises(ProcessChannelQualificationBindingError, match="collector"):
        materialize_process_channel_qualification_binding(
            campaign_root=campaign,
            analysis_path=tmp_path / "analysis-2.json",
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "bad-collector",
        )


def test_rejects_live_campaign_that_differs_from_preservation(tmp_path: Path) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(
        tmp_path
    )
    (campaign / "post-preservation-artifact.txt").write_text(
        "unbound\n", encoding="ascii"
    )

    with pytest.raises(
        ProcessChannelQualificationBindingError, match="preservation"
    ):
        materialize_process_channel_qualification_binding(
            campaign_root=campaign,
            analysis_path=analysis,
            preservation_root=preservation,
            implementation=implementation,
            validator=validator,
            destination=tmp_path / "bad-live-campaign",
        )


def test_runtime_source_is_part_of_process_implementation_identity(
    tmp_path: Path,
) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(
        tmp_path
    )
    first = materialize_process_channel_qualification_binding(
        campaign_root=campaign,
        analysis_path=analysis,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=tmp_path / "binding-first",
    )

    implementation.runtime_coordinator.write_text(
        "component:runtime-coordinator-v2\n", encoding="ascii"
    )
    second = materialize_process_channel_qualification_binding(
        campaign_root=campaign,
        analysis_path=analysis,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=tmp_path / "binding-second",
    )

    assert (
        first.binding.implementation_sha256
        != second.binding.implementation_sha256
    )


def test_adapter_rejects_package_tampering(tmp_path: Path) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(tmp_path)
    root = tmp_path / "binding"
    materialize_process_channel_qualification_binding(
        campaign_root=campaign,
        analysis_path=analysis,
        preservation_root=preservation,
        implementation=implementation,
        validator=validator,
        destination=root,
    )
    (root / "process-channel-configuration.json").write_text("{}\n")
    with pytest.raises(ProcessChannelBundleAdapterError, match="manifest"):
        load_qualified_process_channel(binding_root=root)


def test_binding_and_verification_clis(tmp_path: Path, capsys) -> None:
    campaign, analysis, preservation, implementation, validator = _qualified_inputs(tmp_path)
    destination = tmp_path / "binding"
    assert bind_main([
        str(campaign), str(analysis), str(destination),
        "--preservation", str(preservation),
        "--collector", str(implementation.collector),
        "--bpf-object", str(implementation.bpf_object),
        "--record-schema", str(implementation.record_schema),
        "--jsonl-codec", str(implementation.jsonl_codec),
        "--capture-materializer", str(implementation.capture_materializer),
        "--runtime-coordinator", str(implementation.runtime_coordinator),
        "--runtime-linux", str(implementation.runtime_linux),
        "--outcome-codec", str(implementation.outcome_codec),
        "--boundary-analyzer", str(validator.boundary_analyzer),
        "--boundary-validator", str(validator.boundary_validator),
        "--calibration-codec", str(validator.calibration_codec),
        "--campaign-codec", str(validator.campaign_codec),
    ]) == 0
    bound = json.loads(capsys.readouterr().out)
    assert bound["channel"] == "process-lifecycle"

    assert verify_main([str(destination)]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["verification"] == "pass"
    assert verified["qualification_run_id"] == bound["qualification_run_id"]
