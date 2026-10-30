from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.ambit.production_distributed_capture_package import (
    ProductionDistributedCaptureImplementationSources,
    ProductionDistributedCapturePackageError,
    materialize_production_distributed_capture_package,
    verify_production_distributed_capture_package,
)
from src.ambit.production_distributed_capture_package_cli import main as package_main
from src.ambit.production_distributed_capture import (
    assess_production_distributed_readiness,
    authorize_production_distributed_launch,
)
from src.ambit.schemas.production_distributed_capture import (
    ProductionChannelCaptureScope,
    ProductionDistributedCapturePlan,
    ProductionDistributedChannelScope,
    ProductionNodeCaptureReady,
    ProductionNodeCaptureTerminal,
)
from src.ambit.schemas.sensor_bundle import SensorChannel
from src.ambit.storage.json_production_distributed_capture import (
    decode_production_distributed_capture_plan,
    decode_production_distributed_capture_record,
    write_production_distributed_capture_plan,
    write_production_distributed_capture_record,
)


ROOT = Path(__file__).parents[2]
NOW = datetime(2026, 10, 27, 12, 0, tzinfo=timezone.utc)


def _implementations() -> ProductionDistributedCaptureImplementationSources:
    paths = (
        ROOT / "src/ambit/production_distributed_capture.py",
        ROOT / "src/ambit/schemas/production_distributed_capture.py",
        ROOT / "src/ambit/storage/json_production_distributed_capture.py",
        ROOT / "src/ambit/production_distributed_capture_package.py",
    )
    return ProductionDistributedCaptureImplementationSources(
        coordinator=paths[0],
        coordinator_sha256=hashlib.sha256(paths[0].read_bytes()).hexdigest(),
        schema=paths[1],
        schema_sha256=hashlib.sha256(paths[1].read_bytes()).hexdigest(),
        codec=paths[2],
        codec_sha256=hashlib.sha256(paths[2].read_bytes()).hexdigest(),
        packager=paths[3],
        packager_sha256=hashlib.sha256(paths[3].read_bytes()).hexdigest(),
    )


def _sources(tmp_path: Path) -> tuple[Path, tuple[Path, ...]]:
    scopes = (
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.TARGET_AND_DESCENDANTS,
        ProductionChannelCaptureScope.EXACT_CGROUP,
        ProductionChannelCaptureScope.NODE_SNAPSHOT,
        ProductionChannelCaptureScope.ALLOCATION,
        ProductionChannelCaptureScope.INVOCATION,
        ProductionChannelCaptureScope.RESOURCE_CONDITIONAL,
    )
    nodes = ("white-lion-node1", "white-lion-node3")
    plan = ProductionDistributedCapturePlan(
        run_id="distributed-lammps-001", nonce="a" * 64,
        cluster_name="white-lion", job_id=14230, expected_nodes=nodes,
        release_sha256="b" * 64, compatibility_manifest_sha256="c" * 64,
        sensor_bundle_plan_sha256="d" * 64,
        channel_scopes=tuple(
            ProductionDistributedChannelScope(channel=channel, scope=scope)
            for channel, scope in zip(SensorChannel, scopes)
        ),
        created_at_utc=NOW,
    )
    plan_path = tmp_path / "source-plan.json"
    write_production_distributed_capture_plan(plan_path, plan)
    registrations = []
    for index, node in enumerate(nodes, start=1):
        ready = ProductionNodeCaptureReady(
            run_id=plan.run_id, nonce=plan.nonce,
            cluster_name=plan.cluster_name, job_id=plan.job_id,
            node_name=node,
            boot_id=f"{index}{index}{index}{index}{index}{index}{index}{index}-{index}{index}{index}{index}-4{index}{index}{index}-8{index}{index}{index}-{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}",
            job_cgroup_path=f"/sys/fs/cgroup/slurm/job_14230/{node}",
            job_cgroup_id=100 + index,
            activation_implementation_sha256="e" * 64,
            channel_precondition_sha256=tuple(
                (channel, str(channel_index + 1) * 64)
                for channel_index, channel in enumerate(SensorChannel)
            ),
            ready_at_utc=NOW,
        )
        path = tmp_path / f"{node}.json"
        write_production_distributed_capture_record(path, ready)
        registrations.append(path)
    return plan_path, tuple(registrations)


def test_materializes_and_replays_complete_source_bound_package(tmp_path) -> None:
    plan, registrations = _sources(tmp_path)
    destination = tmp_path / "package"
    result = materialize_production_distributed_capture_package(
        plan_path=plan,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        registration_paths=registrations,
        failure_paths=(),
        implementations=_implementations(),
        assessed_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        destination=destination,
    )

    assert result.readiness.authorized is True
    assert result.authorization is not None
    assert (destination / "SHA256SUMS").is_file()
    replayed = verify_production_distributed_capture_package(
        directory=destination,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        implementations=_implementations(),
    )
    assert replayed == result
    implementations = _implementations()
    assert package_main(
        [
            "verify", str(destination),
            "--plan-sha256", hashlib.sha256(plan.read_bytes()).hexdigest(),
            "--coordinator", str(implementations.coordinator),
            "--coordinator-sha256", implementations.coordinator_sha256,
            "--schema", str(implementations.schema),
            "--schema-sha256", implementations.schema_sha256,
            "--codec", str(implementations.codec),
            "--codec-sha256", implementations.codec_sha256,
            "--packager", str(implementations.packager),
            "--packager-sha256", implementations.packager_sha256,
        ]
    ) == 0


def test_terminal_package_replays_allocation_outcome(tmp_path: Path) -> None:
    plan, registrations = _sources(tmp_path)
    decoded = decode_production_distributed_capture_plan(plan.read_bytes())
    terminals = []
    for index, node in enumerate(decoded.expected_nodes, start=1):
        value = ProductionNodeCaptureTerminal(
            run_id=decoded.run_id,
            job_id=decoded.job_id,
            node_name=node,
            boot_id=f"{index}{index}{index}{index}{index}{index}{index}{index}-{index}{index}{index}{index}-4{index}{index}{index}-8{index}{index}{index}-{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}{index}",
            evidence_manifest_sha256=str(index) * 64,
            sensor_bundle_outcome_sha256=str(index + 2) * 64,
            qualified=True,
            failure_codes=(),
            finished_at_utc=datetime(2026, 10, 27, 12, 2, tzinfo=timezone.utc),
        )
        path = tmp_path / f"terminal-{node}.json"
        write_production_distributed_capture_record(path, value)
        terminals.append(path)
    result = materialize_production_distributed_capture_package(
        plan_path=plan,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        registration_paths=registrations,
        failure_paths=(),
        terminal_paths=tuple(terminals),
        implementations=_implementations(),
        assessed_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        finished_at_utc=datetime(2026, 10, 27, 12, 3, tzinfo=timezone.utc),
        destination=tmp_path / "terminal-package",
    )
    assert result.outcome is not None
    assert result.outcome.qualified is True
    assert (result.directory / "distributed-capture-outcome.json").is_file()
    assert tuple(path.name for path in sorted((result.directory / "terminals").iterdir())) == (
        "white-lion-node1.json", "white-lion-node3.json"
    )


def test_materialization_rejects_observed_authorization_substitution(
    tmp_path,
) -> None:
    plan_path, registrations = _sources(tmp_path)
    plan = decode_production_distributed_capture_plan(plan_path.read_bytes())
    ready = tuple(
        decode_production_distributed_capture_record(path.read_bytes())
        for path in registrations
    )
    plan_sha256 = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    substituted_readiness = assess_production_distributed_readiness(
        plan=plan,
        plan_sha256=plan_sha256,
        registrations=ready,
        failures=(),
        assessed_at_utc=datetime(2026, 10, 27, 12, 2, tzinfo=timezone.utc),
    )
    substituted = authorize_production_distributed_launch(
        plan, substituted_readiness
    )
    observed = tmp_path / "observed-authorization.json"
    write_production_distributed_capture_record(observed, substituted)

    with pytest.raises(
        ProductionDistributedCapturePackageError,
        match="observed authorization disagrees",
    ):
        materialize_production_distributed_capture_package(
            plan_path=plan_path,
            expected_plan_sha256=plan_sha256,
            registration_paths=registrations,
            failure_paths=(),
            observed_authorization_path=observed,
            implementations=_implementations(),
            assessed_at_utc=datetime(
                2026, 10, 27, 12, 1, tzinfo=timezone.utc
            ),
            destination=tmp_path / "substituted-package",
        )


def test_replay_rejects_resealed_registration_substitution(tmp_path) -> None:
    plan, registrations = _sources(tmp_path)
    destination = tmp_path / "package"
    implementations = _implementations()
    materialize_production_distributed_capture_package(
        plan_path=plan,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        registration_paths=registrations,
        failure_paths=(),
        implementations=implementations,
        assessed_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        destination=destination,
    )
    target = destination / "registrations/white-lion-node1.json"
    target.chmod(0o600)
    target.write_bytes(target.read_bytes().replace(b'"job_cgroup_id":101', b'"job_cgroup_id":999'))
    manifest = destination / "SHA256SUMS"
    manifest.chmod(0o600)
    lines = []
    for line in manifest.read_text(encoding="ascii").splitlines():
        _, name = line.split("  ", 1)
        lines.append(f"{hashlib.sha256((destination / name).read_bytes()).hexdigest()}  {name}\n")
    manifest.write_text("".join(lines), encoding="ascii")

    with pytest.raises(
        ProductionDistributedCapturePackageError,
        match="recomputed readiness disagrees",
    ):
        verify_production_distributed_capture_package(
            directory=destination,
            expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
            implementations=implementations,
        )


def test_replay_rejects_extra_provenance_field(tmp_path) -> None:
    plan, registrations = _sources(tmp_path)
    destination = tmp_path / "package"
    implementations = _implementations()
    materialize_production_distributed_capture_package(
        plan_path=plan,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        registration_paths=registrations,
        failure_paths=(),
        implementations=implementations,
        assessed_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        destination=destination,
    )
    provenance = destination / "provenance.json"
    provenance.chmod(0o600)
    document = json.loads(provenance.read_bytes())
    document["undeclared"] = True
    provenance.write_bytes(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    )

    with pytest.raises(ProductionDistributedCapturePackageError, match="provenance is invalid"):
        verify_production_distributed_capture_package(
            directory=destination,
            expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
            implementations=implementations,
        )


def test_replay_rejects_noncanonical_checksum_manifest(tmp_path) -> None:
    plan, registrations = _sources(tmp_path)
    destination = tmp_path / "package"
    implementations = _implementations()
    materialize_production_distributed_capture_package(
        plan_path=plan,
        expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
        registration_paths=registrations,
        failure_paths=(),
        implementations=implementations,
        assessed_at_utc=datetime(2026, 10, 27, 12, 1, tzinfo=timezone.utc),
        destination=destination,
    )
    manifest = destination / "SHA256SUMS"
    manifest.chmod(0o600)
    lines = manifest.read_bytes().splitlines(keepends=True)
    manifest.write_bytes(b"".join(reversed(lines)))

    with pytest.raises(
        ProductionDistributedCapturePackageError,
        match="checksum manifest is noncanonical",
    ):
        verify_production_distributed_capture_package(
            directory=destination,
            expected_plan_sha256=hashlib.sha256(plan.read_bytes()).hexdigest(),
            implementations=implementations,
        )
