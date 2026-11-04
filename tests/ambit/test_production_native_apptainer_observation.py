from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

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

