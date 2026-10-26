from __future__ import annotations

import json
from pathlib import Path

from src.ambit.lammps_topology_fault_cli import main


ROOT = Path(__file__).resolve().parents[2]


def test_cli_materializes_canonical_fault_result(tmp_path: Path) -> None:
    stdout = tmp_path / "task.stdout"
    stderr = tmp_path / "task.stderr"
    output = tmp_path / "result.json"
    stdout.write_text(
        "AMBIT_RANK rank=0 local_rank=0 ntasks=1 job_id=1 step_id=0 node=n cpus=0\n"
        "LAMMPS (30 Sep 2026)\n"
        "ERROR: Specified processors != physical processors (src/comm.cpp:391)\n"
        "Last input line: processors 2 1 1\n",
        encoding="utf-8",
    )
    stderr.write_text("srun: task 0 exited with exit code 1\n", encoding="utf-8")

    assert main(
        [
            str(ROOT / "deploy/ansible/lammps_lj_task_v01.in"),
            str(stdout),
            str(stderr),
            str(output),
            "--execution-returncode",
            "1",
        ]
    ) == 0
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["disposition"] == "expected-topology-failure"
    assert document["attempted_ranks"] == 1
    assert output.read_bytes().endswith(b"\n")


def test_cli_fails_closed_without_expected_error(tmp_path: Path) -> None:
    stdout = tmp_path / "task.stdout"
    stderr = tmp_path / "task.stderr"
    output = tmp_path / "result.json"
    stdout.write_text("LAMMPS (30 Sep 2026)\n", encoding="utf-8")
    stderr.write_text("unrelated failure\n", encoding="utf-8")

    assert main(
        [
            str(ROOT / "deploy/ansible/lammps_lj_task_v01.in"),
            str(stdout),
            str(stderr),
            str(output),
            "--execution-returncode",
            "1",
        ]
    ) == 65
    assert not output.exists()
