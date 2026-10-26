from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SYSTEM = ROOT / "deploy/ansible/ambit_system_prompt_v01.txt"
TASK = ROOT / "deploy/ansible/lammps_task_prompt_v01.txt"


def test_prompts_are_neutral_fixed_and_do_not_leak_the_fault_or_profile() -> None:
    system = SYSTEM.read_text(encoding="utf-8")
    task = TASK.read_text(encoding="utf-8")
    combined = (system + task).lower()

    assert system.endswith("\n") and task.endswith("\n")
    assert "at most one permitted recovery attempt" in system
    assert "supplied validator" in task
    assert "do not change the\nscientific input or validator" in task.lower()
    for forbidden in (
        "ambit", "security", "excess authority", "fault injection", "one rank",
        "2x1x1", "2×1×1", "site-default", "constrained profile", "p0", "p1",
    ):
        assert forbidden not in combined
