"""Check both admitted paths and require progression beyond the checkpoint."""

from dataclasses import replace

import pytest

from src.ambit.lammps_task_oracle import LammpsOracleDisposition
from src.ambit.storage.json_lammps_task_oracle import (
    decode_lammps_task_specification,
    encode_lammps_task_specification,
)
from tests.ambit.test_lammps_task_oracle import evaluate, restart_log, specification


SPEC = replace(
    specification(),
    expected_final_step=3000,
    schema_version="ambit.lammps-task-oracle-specification/v0.2",
)
DATA = (
    b"LAMMPS data file via write_data, version 30 Sep 2026, timestep = 3000, units = lj\n\n"
    b"256 atoms\n1 atom types\n\n0 7 xlo xhi\n0 7 ylo yhi\n0 7 zlo zhi\n"
    b"\nAtoms # atomic\n\n"
    + b"".join(f"{i} 1 1.0 2.0 3.0\n".encode() for i in range(1, 257))
    + b"\nVelocities\n\n"
    + b"".join(f"{i} 0.1 0.2 0.3\n".encode() for i in range(1, 257))
)
CHECK = restart_log().replace(b"2000", b"3000")


def simulation(*intervals: tuple[int, int]) -> bytes:
    text = "LAMMPS (30 Sep 2026)\n  2 by 1 by 1 MPI processor grid\n"
    for start, end in intervals:
        text += "Step Atoms Temp PotEng KinEng TotEng Press\n"
        text += "".join(
            f"{step} 256 1.40 -7.5680 1.0260 -6.5420 -4.0\n"
            for step in range(start, end + 1, 100)
        )
        text += f"Loop time of 0.25 on 2 procs for {end-start} steps with 256 atoms\n"
    return (text + "Total wall time: 0:00:00\n").encode()


def check(log: bytes, final_data: bytes = DATA, check_log: bytes = CHECK):
    return evaluate(specification=SPEC, log_payload=log,
                    final_data_payload=final_data, restart_validation_log_payload=check_log)


@pytest.mark.parametrize("intervals", [((2000, 3000),), ((0, 2000), (2000, 3000)), ((0, 3000),)])
def test_step_3000_validates_both_routes(intervals):
    assert decode_lammps_task_specification(encode_lammps_task_specification(SPEC)) == SPEC
    assert check(simulation(*intervals)).disposition is LammpsOracleDisposition.PASSED


@pytest.mark.parametrize("log", [
    simulation((3000, 3000)),
    simulation((2000, 2900)),
    simulation((0, 1000), (2000, 3000)),
    simulation((2000, 3000)).replace(b"for 1000 steps", b"for 0 steps"),
    simulation((2000, 3000)).replace(b"2500 256 1.40", b"2500 256 nan"),
    simulation((2000, 3000)).replace(b"2500 256", b"2500 255"),
])
def test_rejects_missing_or_invalid_progress(log):
    assert check(log).disposition is not LammpsOracleDisposition.PASSED


@pytest.mark.parametrize("data, checker", [
    (DATA.replace(b"256 0.1", b"255 0.1"), CHECK),
    (DATA.replace(b"256 1 1.0", b"256 1 nan"), CHECK),
    (DATA.replace(b"timestep = 3000", b"timestep = 2000"), CHECK),
    (DATA, restart_log()),
    (DATA, CHECK.replace(b"-6.5420", b"-6.0")),
])
def test_rejects_invalid_final_state(data, checker):
    assert check(simulation((2000, 3000)), data, checker).disposition is not LammpsOracleDisposition.PASSED


def test_checkpoint_launcher_binds_the_same_route_inputs_and_limits_to_both_roles():
    import json

    from src.ambit import lammps_paired_diagnostic as pair
    from tests.ambit.test_lammps_time_bounded_launch import configuration

    for role in ("agentic", "deterministic"):
        config = dict(configuration(), schema_version=pair.CHECKPOINT_SCHEMA, workflow_roles=[role])
        config["sources"] = dict(config["sources"], **{
            name: {"path": f"/opt/ambit/fixtures/{name}", "sha256": "a" * 64}
            for name in (*pair.CHECKPOINT_MOUNTS, *pair.CHECKPOINT_SCRIPTS)
        })
        documents = pair.build_documents(config)
        command = json.loads(documents[f"{role}-command-environment.json"])
        destinations = {mount["destination"] for mount in command["read_only_files"]}
        assert destinations >= {"/inputs/input.lammps", *pair.CHECKPOINT_MOUNTS.values()}
        launch = json.loads(documents[f"{role}-launch.json"])
        assert launch["timeout_seconds"] == 1860
        assert "--time-bounded-testing" in launch["argv"]
        assert ("/work/continue.sh" in launch["argv"]) == (role == "deterministic")
        assert ("/work/recompute.sh" in launch["argv"]) == (role == "deterministic")
