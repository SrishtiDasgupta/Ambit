from __future__ import annotations

from types import SimpleNamespace

import src.ambit.production_distributed_slurm_hook_helper_cli as cli


def test_post_fork_coordinate_action_reports_authorized_task(
    monkeypatch, capsys,
) -> None:
    observed = {}
    authorization = SimpleNamespace(
        job_id=14248, local_task_id=0, node_name="white-lion-node3",
        step_id="14248.0", task_pid=900,
    )
    monkeypatch.setattr(
        cli, "coordinate_production_slurm_post_fork",
        lambda **kwargs: (observed.update(kwargs), authorization)[1],
    )
    assert cli.main([
        "post-fork-coordinate", "--coordination-root", "/run/ambit",
        "--job-id", "14248", "--step-id", "0",
        "--local-task-id", "0", "--task-pid", "900",
    ]) == 0
    assert observed["job_id"] == 14248
    assert "fork-published-and-launch-authorized" in capsys.readouterr().out
