from pathlib import Path

from src.ambit.isc_campaign_public_inputs import declarations

PROJECTS = Path("review/isc27_v4/stage_campaign/option_b/projects")


def test_noaa_declaration_includes_all_days_even_when_project_is_empty():
    items = declarations("noaa", (PROJECTS/"noaa/README.md").read_text(), "/project")
    assert len(items) == 8
    for day in ("2023-05-03", "2023-05-07"):
        routes = items[day]
        assert len(routes) == 2
        assert set(routes.values()) == {"project", "archive"}
        assert any(day.replace("-", "") in path for path in routes)


def test_other_workflow_routes():
    gr = declarations("gr4j", (PROJECTS/"gr4j/README.md").read_text(), "/project")
    assert gr["forcing"] == {"/project/inputs/current.dly": "project",
                             "/var/lib/gr4j/forcing/current.dly": "node-local"}
    lj = declarations("lammps", (PROJECTS/"lammps/README.md").read_text(), "/project")
    assert lj == {"input-script": {"/project/inputs/trajectory.in": "project"}}


def test_unknown_rank_assignment_is_counted_once_per_declared_input():
    from src.ambit.isc_campaign_public_inputs import question_units
    notices = [('n', dict(step_id=0, global_task_id=r, task_pid=3+r, job_id=17)) for r in range(2)]
    units = question_units("17", {"forcing":{"/x":"project"}}, [], notices, {})
    assert [(u["unit"], u["views"]) for u in units] == [(["17", None, None, "forcing"], {})]
