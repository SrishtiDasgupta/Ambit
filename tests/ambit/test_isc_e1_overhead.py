from pathlib import Path
import json

import pytest

from src.ambit.isc_e1_overhead import ordinary_result, trajectory_plan
from src.ambit.study_observer_overhead import BOUNDARY


def test_t001_timer_preserves_the_frozen_route_and_wraps_only_the_science_launcher():
    reference = dict(assignments=[dict(case="a-inline", commands=["fixed inline commands"])],
                     hosts={"white-lion-login": {"scope": "old"}}, files={
        "public/system.data": "retained initial input",
        "src/ambit/trajectory_site.py": 'def launch():\n'
        '        script = "exec " +shlex.join(step)\n'
        '        save_record(scheduler/"submit-intent.json",dict(argv=submit))\n',
    })
    arm = {"id": "ambit-observation-e1-lammps-01-1"}
    actual = trajectory_plan(reference, arm, 1, "/sys/fs/cgroup/qualified", [3600, 7200])
    assert actual["run_id"] == "ambit-worker-profiles-traj-t801"
    assert actual["files"]["public/system.data"] == reference["files"]["public/system.data"]
    assert actual["assignments"][0]["commands"] == reference["assignments"][0]["commands"]
    assert "timed-srun.py" in actual["files"]["src/ambit/trajectory_site.py"]
    assert actual["submission_window_s"] == [3600, 7200]
    assert "timed-srun.py" not in reference["files"]["src/ambit/trajectory_site.py"]


@pytest.mark.parametrize("timer_job,passed", [("777", True), ("888", False)])
def test_lammps_timing_is_bound_to_the_single_verified_job(tmp_path: Path, timer_job: str, passed: bool):
    folder = tmp_path / "ordinary"
    folder.mkdir()
    job = dict(job_id="777", slurm_state="COMPLETED", science="pass", worker_policy_verified=True, sbatch_rc=0)
    (folder / "ordinary-summary.json").write_text(json.dumps(dict(kind="a-inline", dispatch_passed=True, cases=[job])))
    timer = dict(job=timer_job, host="white-lion-node4", clock="CLOCK_MONOTONIC", boundary=BOUNDARY,
                 start_ns=100, stop_ns=150, rc=0)
    (folder / "scientific-timing.json").write_text(json.dumps(timer))
    arm = {"id": "ambit-observation-e1-lammps-01-1"}
    result = ordinary_result(tmp_path, arm, {}, ["white-lion-login", "white-lion-node4"])
    assert result["verified"] is passed
    assert result["elapsed_ns"] == (50 if passed else None)
