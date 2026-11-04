from __future__ import annotations

import hashlib
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import src.ambit.production_native_apptainer_observation as observation

from src.ambit.production_native_apptainer_observation import (
    ProductionNativeApptainerObservationError,
    decode_production_native_apptainer_invocation,
    encode_production_native_apptainer_invocation,
    observe_production_native_apptainer_invocation,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _argv_sha(argv: tuple[str, ...]) -> str:
    payload = (json.dumps(list(argv), separators=(",", ":")) + "\n").encode()
    return hashlib.sha256(payload).hexdigest()


def _freeze(path: Path, payload: bytes) -> None:
    path.write_bytes(payload)
    path.chmod(0o444)


def test_observes_exact_native_apptainer_invocation(tmp_path: Path) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"apptainer\n")
    _freeze(image, b"sif\n")
    worker = (
        "/opt/ambit/lammps/bin/lmp",
        "-in",
        "/ambit/input/input.lammps",
        "-log",
        "/ambit/output/log.lammps",
    )
    argv = (
        str(apptainer),
        "exec",
        "--bind",
        "/source:/ambit/input/input.lammps:ro",
        "--pwd",
        "/ambit/output",
        str(image),
        *worker,
    )

    value = observe_production_native_apptainer_invocation(
        run_id="run-1",
        cluster_name="white-lion",
        job_id=42,
        step_number=0,
        node_name="white-lion-node1",
        global_task_id=3,
        local_task_id=1,
        task_pid=1234,
        job_argv=argv,
        expected_apptainer_sha256=_sha(apptainer),
        expected_image_sha256=_sha(image),
        expected_workload_argv_sha256=_argv_sha(worker),
    )

    assert value.apptainer_path == str(apptainer)
    assert value.image_path == str(image)
    assert value.workload_argv == worker
    assert value.workload_argv_sha256 == _argv_sha(worker)
    assert value.verification == "pass"
    assert decode_production_native_apptainer_invocation(
        encode_production_native_apptainer_invocation(value)
    ) == value


@pytest.mark.parametrize(
    "mutation",
    [
        lambda argv: ("relative/apptainer", *argv[1:]),
        lambda argv: (argv[0], "run", *argv[2:]),
        lambda argv: (*argv[:2], "--unknown", *argv[2:]),
        lambda argv: (*argv[:-1], "substituted"),
    ],
)
def test_rejects_unobserved_or_substituted_invocation(
    tmp_path: Path, mutation
) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"apptainer\n")
    _freeze(image, b"sif\n")
    worker = ("/opt/ambit/lammps/bin/lmp", "-in", "/input")
    argv = (
        str(apptainer), "exec", "--pwd", "/work", str(image), *worker
    )
    with pytest.raises(ProductionNativeApptainerObservationError):
        observe_production_native_apptainer_invocation(
            run_id="run-1",
            cluster_name="white-lion",
            job_id=42,
            step_number=0,
            node_name="white-lion-node1",
            global_task_id=0,
            local_task_id=0,
            task_pid=1234,
            job_argv=mutation(argv),
            expected_apptainer_sha256=_sha(apptainer),
            expected_image_sha256=_sha(image),
            expected_workload_argv_sha256=_argv_sha(worker),
        )


def test_accepts_one_exact_frozen_apptainer_artifact_from_approved_set(
    tmp_path: Path,
) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"compute-node-variant\n")
    _freeze(image, b"sif\n")
    worker = ("/opt/ambit/lammps/bin/lmp", "-in", "/input")
    argv = (
        str(apptainer), "exec", "--bind", "/input:/input:ro",
        "--pwd", "/work", str(image), *worker,
    )

    value = observe_production_native_apptainer_invocation(
        run_id="run-1",
        cluster_name="white-lion",
        job_id=42,
        step_number=0,
        node_name="white-lion-node1",
        global_task_id=0,
        local_task_id=0,
        task_pid=1234,
        job_argv=argv,
        expected_apptainer_sha256s=("0" * 64, _sha(apptainer)),
        expected_image_sha256=_sha(image),
        expected_workload_argv_sha256=_argv_sha(worker),
    )

    assert value.apptainer_sha256 == _sha(apptainer)


def test_accepts_one_exact_frozen_workload_command_from_approved_set(
    tmp_path: Path,
) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"apptainer\n")
    _freeze(image, b"sif\n")
    initial = ("/opt/ambit/lammps/bin/lmp", "-in", "/input")
    restart = ("/opt/ambit/lammps/bin/lmp", "-in", "/restart")
    argv = (
        str(apptainer), "exec", "--bind", "/input:/input:ro",
        "--pwd", "/work", str(image), *restart,
    )

    value = observe_production_native_apptainer_invocation(
        run_id="run-1",
        cluster_name="white-lion",
        job_id=42,
        step_number=1,
        node_name="white-lion-node1",
        global_task_id=0,
        local_task_id=0,
        task_pid=1234,
        job_argv=argv,
        expected_apptainer_sha256=_sha(apptainer),
        expected_image_sha256=_sha(image),
        expected_workload_argv_sha256s=tuple(
            sorted((_argv_sha(initial), _argv_sha(restart)))
        ),
    )

    assert value.workload_argv == restart
    assert value.workload_argv_sha256 == _argv_sha(restart)


def test_coalesces_concurrent_hashes_for_one_stable_invocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"apptainer\n")
    _freeze(image, b"sif\n")
    worker = ("/opt/ambit/lammps/bin/lmp", "-in", "/input")
    argv = (
        str(apptainer), "exec", "--bind", "/input:/input:ro",
        "--pwd", "/work", str(image), *worker,
    )
    expected_apptainer = _sha(apptainer)
    expected_image = _sha(image)
    expected_worker = _argv_sha(worker)
    real_read = os.read
    nonempty_reads = 0

    def counted_read(descriptor: int, size: int) -> bytes:
        nonlocal nonempty_reads
        payload = real_read(descriptor, size)
        if payload:
            nonempty_reads += 1
            time.sleep(0.02)
        return payload

    monkeypatch.setattr(observation.os, "read", counted_read)

    def observe(local_task_id: int) -> None:
        observe_production_native_apptainer_invocation(
            run_id="run-1",
            cluster_name="white-lion",
            job_id=42,
            step_number=0,
            node_name="white-lion-node1",
            global_task_id=local_task_id,
            local_task_id=local_task_id,
            task_pid=1234 + local_task_id,
            job_argv=argv,
            expected_apptainer_sha256=expected_apptainer,
            expected_image_sha256=expected_image,
            expected_workload_argv_sha256=expected_worker,
        )

    with ThreadPoolExecutor(max_workers=8) as workers:
        tuple(workers.map(observe, range(8)))

    assert nonempty_reads == 2


def test_cached_digest_is_invalidated_by_file_identity_change(
    tmp_path: Path
) -> None:
    apptainer = tmp_path / "apptainer"
    image = tmp_path / "lammps.sif"
    _freeze(apptainer, b"apptainer\n")
    _freeze(image, b"sif-one\n")
    worker = ("/opt/ambit/lammps/bin/lmp", "-in", "/input")
    argv = (
        str(apptainer), "exec", "--bind", "/input:/input:ro",
        "--pwd", "/work", str(image), *worker,
    )
    arguments = {
        "run_id": "run-1",
        "cluster_name": "white-lion",
        "job_id": 42,
        "step_number": 0,
        "node_name": "white-lion-node1",
        "global_task_id": 0,
        "local_task_id": 0,
        "task_pid": 1234,
        "job_argv": argv,
        "expected_apptainer_sha256": _sha(apptainer),
        "expected_image_sha256": _sha(image),
        "expected_workload_argv_sha256": _argv_sha(worker),
    }
    observe_production_native_apptainer_invocation(**arguments)

    image.chmod(0o644)
    image.write_bytes(b"sif-two\n")
    image.chmod(0o444)

    with pytest.raises(
        ProductionNativeApptainerObservationError,
        match="observed invocation disagrees with frozen identity",
    ):
        observe_production_native_apptainer_invocation(**arguments)

