from src.ambit.isc_campaign_v4_normalize import submission_owners, obligations
from src.ambit.isc_campaign_v4_analysis import score


def test_transitive_credit_needs_one_root_and_verified_submitter_scope():
    root = (None, {"executor_calls": ["call-A"]})
    def submit(parent, step):
        return parent, {"step": step, "verified_job_scope": parent, "batch_origin": {"verified": True},
                        "tree": {"step": str(step)} if step is not None else None,
                        "launcher_step_calls": ["call-A"] if step == "7" else []}
    graph = {"4": submit("3", "7"), "3": submit("2", None), "2": root,
             "5": ("2", {"step": None}), "6": submit("7", "0"), "7": submit("6", "0"),
             "8": (None, {"executor_calls": ["A", "B"]}), "9": ("2", {"step":"extern","verified_job_scope":"2"})}
    assert submission_owners(graph, {"2": [], "3": []}) == {"2":["call-A"], "3":["call-A"], "4":["call-A"]}


def test_q1_bind_equivalence_preserves_origin_and_raw_answer():
    observed = {"origin":"staged","path":"/seed/input"}
    expected = {"origin":"staged","path":"/home/job/file"}
    unit = dict(question="Q1", unit=["job"], eligible=True, path_aliases=[["/seed/input","/home/job/file"]],
                views={"V2":dict(label="resolved",value=observed,evidence=["open"])},
                truth=dict(source="fixed_fixture",value=expected,evidence=["bind"]))
    def result():
        return next(r for r in score([unit])["rows"] if r["view"]=="V2")
    assert result()["outcome"]=="correct" and result()["value"]==observed
    unit["path_aliases"].append(["/seed/input", "/other/file"])
    assert result()["outcome"]=="wrong"
    unit["path_aliases"].pop()
    expected["origin"]="archive"
    assert result()["outcome"]=="wrong"


def test_lammps_script_from_primary_rank_arguments(tmp_path):
    (tmp_path/"fixture.json").write_text('{"workflow":"lammps"}')
    job = {"job":"7","recipe":"seed"}
    ops = [dict(job="7",step="0",rank=0,operation="exec",filename="/opt/ambit/lammps/bin/lmp",
                argv=["lmp","-in","/inputs/a.in"]),dict(job="7",step="1",rank=0,operation="exec",
                filename="/opt/ambit/lammps/bin/lmp",argv=["lmp","-in","/checker/check.in"])]
    def paths():
        return obligations(tmp_path,{"files":{"fixture.json":{}}},job,ops)[0]["paths"]
    assert paths()==["/inputs/a.in"]
    ops.append(dict(ops[0],argv=["lmp","-in","/inputs/b.in"]))
    assert paths()==[]
