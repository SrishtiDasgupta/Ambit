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


def test_unranked_job_reads_respect_view_visibility_and_job_scope():
    from src.ambit.isc_campaign_public_inputs import question_units
    base = dict(job="17", step=None, rank=None, host="n", boot="b", pid=42, birth=10, cgroup=100)
    image = dict(base, operation="exec", at=11, evidence={"ordinal": 1})
    opened = dict(base, operation="open", at=12, success=True, read=True, path="/x",
                  host_path="/x", application=True, evidence={"ordinal": 2},
                  q1_task_lineage=dict(step="2", rank=1, evidence=[{"ordinal": 9}]))
    items = {"forcing": {"/x": "project"}}

    anchor = dict(image, pid=40, rank=1, step="2", at=9, lineage_clean=True)
    notices = [("n", dict(job_id=17, step_id=2, global_task_id=1, task_pid=40))]

    def answers(rows):
        unit, = question_units("17", items, [anchor, *rows], notices, {})
        assert unit["unit"] == ["17", "2" if unit["views"] else None, None, "forcing"]
        return set(unit["views"])

    assert answers([image, opened]) == {"AMBIT", "V2", "V4"}
    assert answers([image, dict(opened, application=False)]) == {"AMBIT"}
    assert answers([dict(image, birth=5), opened]) == {"AMBIT"}
    for change in (dict(success=False), dict(read=False), dict(q1_task_lineage={}), dict(cgroup=101), dict(host="other"), dict(boot="old"),
                   dict(at=8), dict(job="18"), dict(job=None)):
        assert answers([image, dict(opened, **change)]) == set()


def test_batch_read_requires_script_ancestry_in_the_same_leaf():
    from src.ambit.isc_campaign_public_inputs import question_units
    base = dict(job="17", step=None, rank=None, host="n", boot="b", cgroup=101,
                lineage_clean=True, uid=1000, evidence={"file": "capture"})
    script_birth = dict(base, operation="fork", at=1, birth=1, pid=40, creator_uid=0,
                        creator_comm="slurmstepd", creator_pid=5)
    script = dict(base, operation="exec", at=2, birth=1, pid=40,
                  filename="/var/spool/slurmd/job17/slurm_script")
    child = dict(base, operation="fork", at=3, birth=3, pid=41, creator_uid=1000,
                 creator_comm="bash", creator_pid=40)
    opened = dict(base, operation="open", at=4, birth=3, pid=41, path="/x", host_path="/x",
                  success=True, read=True)
    for fork, expected in [(child, {"AMBIT"}), (dict(child, creator_comm="sshd"), set()),
                           (dict(child, creator_pid=99), set())]:
        unit, = question_units("17", {"forcing": {"/x": "project"}},
                               [script_birth, script, fork, opened], [], {})
        assert set(unit["views"]) == expected
        assert unit["unit"][1] == ("batch" if expected else None)
