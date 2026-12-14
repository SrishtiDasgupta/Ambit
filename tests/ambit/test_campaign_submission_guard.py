from src.ambit.isc_campaign_submission_guard import batch_origin, outside_launches
from src.ambit.isc_campaign_v4_normalize import submission_owners
from src.ambit.isc_campaign_v4_analysis import credit


def event(kind,pid,at,**fields):
    return dict(operation=kind,pid=pid,at=at,job="1",host="n",boot="b",evidence={"ordinal":at},**fields)


def chain():
    return [event("fork",2,3,creator_pid=1,creator_uid=0,creator_comm="slurmstepd"),
            event("exec",2,4,uid=42,cgroup=17,filename="/var/spool/slurmd/job1/slurm_script"),
            event("fork",3,5,creator_pid=2,creator_uid=42,creator_comm="slurm_script"),
            event("exec",3,6,uid=42,cgroup=17,lineage_clean=True,filename="/usr/bin/sbatch")]


def owners(rows,external,step=None):
    child=rows[-1]
    guard=batch_origin(child,rows)
    graph={"1":(None,dict(executor_calls=["A"])),
           "2":("1",dict(step=step,verified_job_scope="1",batch_origin=guard))}
    return submission_owners(graph,{"1":external}).get("2",[])


def test_batch_requires_uid_chain_script_leaf_and_root_slurmstepd():
    rows=chain()
    assert owners(rows,[])==["A"]
    for index,changes in [(0,dict(creator_comm="other")),(0,dict(creator_uid=42)),
                          (1,dict(cgroup=16)),(2,dict(creator_uid=0)),(2,dict(creator_uid=43)),
                          (3,dict(lineage_clean=False))]:
        changed=rows.copy()
        changed[index]=dict(changed[index],**changes)
        assert owners(changed,[])==[]
    assert owners(rows[1:],[])==[]


def test_adopted_ssh_then_sbatch_is_unknown():
    rows=chain()
    rows[2]=dict(rows[2],creator_comm="sshd")
    assert owners(rows,[])==[]


def test_external_srun_jobid_then_sbatch_is_unknown():
    rows=chain()
    job=dict(job="1",start="1970-01-01T00:00:10",end="1970-01-01T00:00:20")
    for tool,args in [('srun',['--jobid=1']),('salloc',['--jobid','1']),('sattach',['1.0'])]:
        launcher=dict(rows[-1],job=None,filename='/usr/bin/'+tool,argv=[tool,*args],
                      realtime_min_ns=12_000_000_000,realtime_max_ns=12_000_000_001)
        assert owners(rows,outside_launches(job,[launcher]),step="0")==[]
        assert owners(rows,outside_launches(job,[dict(launcher,realtime_max_ns=1)]),step="0")==[]
        assert owners(rows,outside_launches(job,[dict(launcher,realtime_min_ns=99_000_000_000)]),step="0")==[]


def test_verified_batch_inherits_without_outside_launcher_or_clock_checks():
    rows = chain()
    launcher = dict(rows[-1], job=None, filename="/usr/bin/srun",
                    realtime_min_ns=1, realtime_max_ns=2)
    child = dict(step="batch", verified_job_scope="1", tree={"step": "batch"},
                 executor_calls=[])
    graph = {"1": (None, dict(executor_calls=["A"])), "2": ("1", child)}
    diagnostics = {}
    job = dict(job="1", start="1970-01-01T00:00:10", end="1970-01-01T00:00:20")
    assert submission_owners(graph, {"1": outside_launches(job, [launcher])},
                             strict_tree=True, ambiguities=diagnostics) == {"1": ["A"], "2": ["A"]}
    assert diagnostics == {}


def test_external_inventory_needs_no_scheduler_times():
    assert outside_launches({"job": "1"}, []) == []


def test_withheld_inheritance_is_ambiguous_without_reassigning_a_witnessed_step():
    gap = dict(reason="ambiguous", source_job="1", outside_launches=[{"pid": 7}])
    operation = dict(job="2", tree={"step": "0"}, inheritance_ambiguity=gap)
    assert credit(operation, {"A": {}, "B": {}}, {}) == (None, "ambiguous")
    assert credit(dict(operation, launcher_step_calls=["B"]),
                  {"A": {}, "B": {}}, {}) == ("B", "unique")


def test_ambiguity_propagates_through_multiple_inherited_submissions():
    child = dict(tree={"step": "3"}, verified_job_scope="1", executor_calls=[])
    grandchild = dict(tree={"step": "batch"}, verified_job_scope="2", executor_calls=[])
    graph = {"1": (None, dict(executor_calls=["A"])),
             "2": ("1", child), "3": ("2", grandchild)}
    diagnostics = {}
    assert submission_owners(graph, {"1": ["external"], "2": []},
                             strict_tree=True, ambiguities=diagnostics) == {"1": ["A"]}
    assert diagnostics[("3", None)]["reason"] == "ambiguous"
