from __future__ import annotations

import hashlib
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.production_distributed_node_service_linux as service
from src.ambit.storage.json_production_distributed_node_service import (
    encode_production_distributed_node_service_configuration,
)
from tests.ambit.test_json_production_distributed_node_service import (
    configuration,
)
from src.ambit.schemas.production_distributed_node_service import (
    PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
    ProductionNativeSnapshotInputs,
)


def test_loads_only_exact_owned_canonical_configuration(tmp_path: Path) -> None:
    expected = configuration()
    payload = encode_production_distributed_node_service_configuration(expected)
    source = tmp_path / "service.json"
    source.write_bytes(payload)

    assert service.load_production_distributed_node_service_configuration(
        path=source,
        expected_sha256=hashlib.sha256(payload).hexdigest(),
        trusted_uid=os.getuid(),
    ) == expected
    with pytest.raises(
        service.ProductionDistributedNodeServiceLinuxError,
        match="digest disagrees",
    ):
        service.load_production_distributed_node_service_configuration(
            path=source,
            expected_sha256="0" * 64,
            trusted_uid=os.getuid(),
        )


def test_service_binds_plan_runtime_sealer_and_supervisor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = replace(
        configuration(),
        activation_implementation_sha256=(
            hashlib.sha256(b"activation").hexdigest()
        ),
    )
    observed: dict[str, object] = {}
    spool = SimpleNamespace(step=Path("/run/ambit/distributed/job_14300/step_0"))
    plan = SimpleNamespace(
        run_id=expected.run_id,
        job_id=expected.job_id,
        cluster_name="white-lion",
        expected_nodes=(expected.node_name,),
    )
    terminal = SimpleNamespace(
        run_id=expected.run_id,
        job_id=expected.job_id,
        node_name=expected.node_name,
        qualified=True,
    )
    monkeypatch.setattr(service.os, "uname", lambda: SimpleNamespace(
        nodename=expected.node_name
    ))
    monkeypatch.setattr(
        service,
        "_stable_bytes",
        lambda path, trusted_uid, label: (
            b"activation" if path == expected.activation_implementation else b""
        ),
    )
    monkeypatch.setattr(
        service, "production_slurm_hook_spool", lambda **kwargs: spool
    )
    monkeypatch.setattr(
        service,
        "load_production_slurm_hook_plan",
        lambda **kwargs: (plan, expected.plan_sha256),
    )

    class Sealer:
        def __init__(self, **kwargs):
            observed["sealer"] = kwargs

        def __call__(self, results):
            raise AssertionError("not called by service construction")

    class Factory:
        def __init__(self, **kwargs):
            observed["factory"] = kwargs

        def __call__(self, activation):
            raise AssertionError("not called by mocked supervisor")

    monkeypatch.setattr(service, "ProductionDistributedNodeSealer", Sealer)
    monkeypatch.setattr(service, "ProductionDistributedNodeRuntimeFactory", Factory)
    monkeypatch.setattr(
        service,
        "run_production_distributed_deferred_node_supervisor",
        lambda **kwargs: (observed.update(supervisor=kwargs), terminal)[1],
    )

    assert service.run_production_distributed_node_service(
        configuration=expected, effective_uid=0
    ) is terminal
    assert observed["factory"]["plan"] is plan
    assert observed["factory"]["runtime_configuration"] == expected.runtime
    assert observed["factory"]["sealer"] is not None
    assert observed["supervisor"]["activator"] is not None
    assert observed["supervisor"]["socket_path"] == spool.step / "supervisor.sock"


def test_materializer_publishes_only_plan_bound_step_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = configuration()
    observed = {}
    spool = SimpleNamespace(
        step=Path("/run/ambit/distributed/job_14300/step_0")
    )
    plan = SimpleNamespace(
        run_id=expected.run_id,
        job_id=expected.job_id,
        cluster_name=expected.runtime.cluster_name,
        expected_nodes=(expected.node_name,),
    )
    monkeypatch.setattr(
        service.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        service, "production_slurm_hook_spool", lambda **kwargs: spool
    )
    monkeypatch.setattr(
        service,
        "load_production_slurm_hook_plan",
        lambda **kwargs: (plan, expected.plan_sha256),
    )
    monkeypatch.setattr(
        service,
        "write_production_distributed_node_service_configuration",
        lambda path, value: observed.update(path=path, value=value),
    )

    destination, digest = (
        service.materialize_production_distributed_node_service_configuration(
            configuration=expected, effective_uid=0
        )
    )
    assert destination == spool.step / "node-service.json"
    assert observed == {"path": destination, "value": expected}
    assert digest == hashlib.sha256(
        encode_production_distributed_node_service_configuration(expected)
    ).hexdigest()


def test_materializer_rejects_configuration_not_bound_to_plan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected = configuration()
    monkeypatch.setattr(
        service.os,
        "uname",
        lambda: SimpleNamespace(nodename=expected.node_name),
    )
    monkeypatch.setattr(
        service,
        "production_slurm_hook_spool",
        lambda **kwargs: SimpleNamespace(step=Path("/run/ambit/step_0")),
    )
    monkeypatch.setattr(
        service,
        "load_production_slurm_hook_plan",
        lambda **kwargs: (
            SimpleNamespace(
                run_id="substituted-run",
                job_id=expected.job_id,
                cluster_name=expected.runtime.cluster_name,
                expected_nodes=(expected.node_name,),
            ),
            expected.plan_sha256,
        ),
    )
    with pytest.raises(
        service.ProductionDistributedNodeServiceLinuxError,
        match="disagrees with trusted plan",
    ):
        service.materialize_production_distributed_node_service_configuration(
            configuration=expected, effective_uid=0
        )


def test_service_rejects_wrong_node_before_loading_spool(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        service.os, "uname", lambda: SimpleNamespace(nodename="wrong-node")
    )
    with pytest.raises(
        service.ProductionDistributedNodeServiceLinuxError,
        match="identity is invalid",
    ):
        service.run_production_distributed_node_service(
            configuration=configuration(), effective_uid=0
        )


def test_stages_digest_bound_snapshot_controls_under_private_runtime_root(
    tmp_path: Path,
) -> None:
    runtime_root = tmp_path / "runtime"
    runtime_root.mkdir(mode=0o700)
    sources = {}
    for name in (
        "credential_classification", "credential_configuration",
        "credential_implementation", "device_configuration",
        "device_implementation", "scontrol",
    ):
        path = tmp_path / name
        path.write_bytes(f"{name}\n".encode())
        if name == "scontrol":
            path.chmod(0o755)
        sources[name] = path
    digests = {
        name: hashlib.sha256(path.read_bytes()).hexdigest()
        for name, path in sources.items()
    }
    expected = replace(
        configuration(),
        runtime=replace(configuration().runtime, coordination_root=runtime_root),
        workload_image_sha256="1" * 64,
        workload_command_argv_sha256="2" * 64,
        apptainer_executable_sha256="3" * 64,
        snapshot_inputs=ProductionNativeSnapshotInputs(
            **{
                **sources,
                **{f"{name}_sha256": digest for name, digest in digests.items()},
            }
        ),
        schema_version=PRODUCTION_DISTRIBUTED_NODE_SERVICE_SCHEMA_V04,
    )

    captured = service._stage_snapshot_configuration(
        expected, trusted_uid=os.getuid()
    )

    assert captured.coordination_root == runtime_root
    assert captured.credential_classification_relative_path == (
        "snapshot-controls/credential-classification.json"
    )
    assert (runtime_root / captured.credential_classification_relative_path).read_bytes() == sources[
        "credential_classification"
    ].read_bytes()
    assert captured.scontrol_path == sources["scontrol"]
