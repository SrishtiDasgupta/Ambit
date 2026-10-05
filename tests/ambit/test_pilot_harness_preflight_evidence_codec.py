from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ambit.pilot_harness_preflight import (
    PilotHarnessClusterProbeStatus,
    PilotHarnessPathKind,
    PilotHarnessPathObservation,
    PilotHarnessPreflightDisposition,
    PilotHarnessPreflightFailureCode,
    PilotHarnessPreflightObservation,
    PilotHarnessPreflightResult,
)
from src.ambit.pilot_harness_preflight_evidence import (
    PilotHarnessClusterProbeMetadata,
    build_pilot_harness_cluster_probe_metadata,
)
from src.ambit.pilot_harness_preflight_linux import PilotHarnessClusterProbeCapture
from src.ambit.storage.json_pilot_harness_preflight import (
    PilotHarnessPreflightEvidenceDecodeError,
    decode_pilot_harness_cluster_probe_metadata,
    decode_pilot_harness_preflight_observation,
    decode_pilot_harness_preflight_result,
    encode_pilot_harness_cluster_probe_metadata,
    encode_pilot_harness_preflight_observation,
    encode_pilot_harness_preflight_result,
)


def regular(path: str, digest: str) -> PilotHarnessPathObservation:
    return PilotHarnessPathObservation(
        path=Path(path),
        kind=PilotHarnessPathKind.REGULAR,
        owner_uid=0,
        mode=0o400,
        sha256=digest,
    )


def observation() -> PilotHarnessPreflightObservation:
    return PilotHarnessPreflightObservation(
        deployment_plan_sha256="1" * 64,
        effective_uid=0,
        node_name="white-lion-node1",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        cluster_probe_status=PilotHarnessClusterProbeStatus.SUCCEEDED,
        cluster_name="white-lion",
        cgroup_filesystem="cgroup2fs",
        kernel_release="5.15.0-194-generic",
        kernel_btf=regular("/sys/kernel/btf/vmlinux", "2" * 64),
        batch_plan=regular("/var/lib/ambit/pilot/plans/batch.json", "3" * 64),
        coordination_root=PilotHarnessPathObservation(
            path=Path("/nfshome/user_srishti/pilot/coordination"),
            kind=PilotHarnessPathKind.DIRECTORY,
            owner_uid=39200065,
            mode=0o700,
            sha256=None,
        ),
        evidence_root=PilotHarnessPathObservation(
            path=Path("/var/lib/ambit/pilot/evidence/run-001"),
            kind=PilotHarnessPathKind.MISSING,
            owner_uid=None,
            mode=None,
            sha256=None,
        ),
        evidence_parent=PilotHarnessPathObservation(
            path=Path("/var/lib/ambit/pilot/evidence"),
            kind=PilotHarnessPathKind.DIRECTORY,
            owner_uid=0,
            mode=0o700,
            sha256=None,
        ),
        artifacts=(
            regular("/opt/ambit/collector", "4" * 64),
            regular("/opt/ambit/program.bpf.o", "5" * 64),
        ),
    )


def result() -> PilotHarnessPreflightResult:
    return PilotHarnessPreflightResult(
        disposition=PilotHarnessPreflightDisposition.PASS,
        failure_codes=(),
        deployment_plan_sha256="1" * 64,
        node_name="white-lion-node1",
        boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
        kernel_release="5.15.0-194-generic",
        kernel_btf_sha256="2" * 64,
    )


def probe_metadata() -> PilotHarnessClusterProbeMetadata:
    capture = PilotHarnessClusterProbeCapture(
        status=PilotHarnessClusterProbeStatus.SUCCEEDED,
        argv=("/usr/bin/scontrol", "show", "config"),
        timeout_seconds=10,
        exit_code=0,
        stdout=b"ClusterName = white-lion\n",
        stderr=b"",
    )
    return build_pilot_harness_cluster_probe_metadata(capture)


@pytest.mark.parametrize(
    ("value", "encoder", "decoder", "schema"),
    (
        (
            observation(),
            encode_pilot_harness_preflight_observation,
            decode_pilot_harness_preflight_observation,
            "ambit.pilot-harness-preflight-observation/v0.1",
        ),
        (
            probe_metadata(),
            encode_pilot_harness_cluster_probe_metadata,
            decode_pilot_harness_cluster_probe_metadata,
            "ambit.pilot-harness-cluster-probe/v0.1",
        ),
        (
            result(),
            encode_pilot_harness_preflight_result,
            decode_pilot_harness_preflight_result,
            "ambit.pilot-harness-preflight-result/v0.1",
        ),
    ),
)
def test_preflight_evidence_codecs_round_trip_canonical_bytes(
    value: object,
    encoder: object,
    decoder: object,
    schema: str,
) -> None:
    payload = encoder(value)

    assert payload.endswith(b"\n")
    assert json.loads(payload)["schema_version"] == schema
    assert decoder(payload) == value


def test_probe_metadata_binds_exact_raw_files() -> None:
    metadata = probe_metadata()

    assert metadata.stdout_relative_path == "cluster-probe.stdout"
    assert metadata.stdout_size_bytes == len(b"ClusterName = white-lion\n")
    assert metadata.stdout_sha256 == (
        "af6568bc632c8353974cf35f80b8eb54858e05cffa2f9ab1802bde679ddedbae"
    )
    assert metadata.stderr_relative_path == "cluster-probe.stderr"
    assert metadata.stderr_size_bytes == 0
    assert metadata.stderr_sha256 == (
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    )


@pytest.mark.parametrize(
    ("encoder", "value", "decoder"),
    (
        (
            encode_pilot_harness_preflight_observation,
            observation(),
            decode_pilot_harness_preflight_observation,
        ),
        (
            encode_pilot_harness_cluster_probe_metadata,
            probe_metadata(),
            decode_pilot_harness_cluster_probe_metadata,
        ),
        (
            encode_pilot_harness_preflight_result,
            result(),
            decode_pilot_harness_preflight_result,
        ),
    ),
)
def test_codecs_reject_unknown_missing_and_noncanonical_json(
    encoder: object, value: object, decoder: object
) -> None:
    payload = encoder(value)
    document = json.loads(payload)
    unknown = dict(document)
    unknown["unknown"] = True
    missing = dict(document)
    del missing[next(iter(missing))]

    for invalid in (
        json.dumps(unknown).encode("utf-8"),
        json.dumps(missing).encode("utf-8"),
        json.dumps(document, indent=2).encode("utf-8") + b"\n",
        payload[:-1],
    ):
        with pytest.raises(PilotHarnessPreflightEvidenceDecodeError):
            decoder(invalid)


def test_result_rejects_disposition_that_disagrees_with_failures() -> None:
    with pytest.raises(ValueError):
        PilotHarnessPreflightResult(
            disposition=PilotHarnessPreflightDisposition.PASS,
            failure_codes=(PilotHarnessPreflightFailureCode.NOT_ROOT,),
            deployment_plan_sha256="1" * 64,
            node_name="white-lion-node1",
            boot_id="292742ba-1227-4ef5-972e-12856c2032cd",
            kernel_release="5.15.0-194-generic",
            kernel_btf_sha256="2" * 64,
        )


def test_preflight_evidence_codec_is_public() -> None:
    from src.ambit import storage

    assert (
        storage.encode_pilot_harness_preflight_observation
        is encode_pilot_harness_preflight_observation
    )
    assert (
        storage.decode_pilot_harness_preflight_result
        is decode_pilot_harness_preflight_result
    )
