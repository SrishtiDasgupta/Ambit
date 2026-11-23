"""Prospective trajectory qualification boundaries."""
import json
import time
from hashlib import sha256
from types import SimpleNamespace

import pytest

from src.ambit.trajectory_science import pair_counts, read_histograms
from src.ambit.trajectory_controls import (commands_for, validate_plan, trajectory_terminal,
                                          dispatch_route, matches_open, rank_coverage)


def test_periodic_pair_and_left_closed_edge():
    points=[(0.25,0,0),(9.75,0,0),(1.25,0,0)]
    assert pair_counts(points,(10,10,10),4,2)==[0,1,1,1]


@pytest.mark.parametrize("text",["4 1\n1 .5 0\n","4 1\n1 .5 0\n4 1\n1 .5 0\n","4 2\n1 .5 0\n2 1.5 0\n"])
def test_rejects_missing_duplicate_or_wrong_bin_count(text):
    with pytest.raises(ValueError):
        read_histograms(text,[4,8],1,1,256)


def test_other_workflow_and_checker_pin_rejected():
    for schema in ("ambit.seeded-heat-fixed/v1","ambit.hermes-qualification-input/v0.3"):
        with pytest.raises(ValueError):
            validate_plan({"schema":schema},"bad")
    from src.ambit.trajectory_controls import WORKFLOW, SCHEMA
    with pytest.raises(ValueError):
        validate_plan(dict(schema=SCHEMA,workflow=WORKFLOW,checker_sha256="old"),"different")


@pytest.mark.parametrize("route",["in-run","deferred","missing"])
def test_entry_dispatch_and_duplicate_submission(tmp_path,route):
    for name in ["stage","project","journal"]:
        (tmp_path/name).mkdir()
    (tmp_path/"stage/system.data").write_bytes(b"test atom input")
    launches=[]
    def launch(kind,attempt,end):
        launches.append(kind)
        if kind=="produce":
            (tmp_path/"frames.dump").write_text("sample")
        if kind=="analyze":
            (tmp_path/"frames.dump").read_bytes()
        return dict(state="completed",job_id=str(100+len(launches)),slurm_state="COMPLETED",sbatch_rc=0,
                    worker_policy_verified=True,science="intermediate" if kind=="produce" else "pass")
    terminal=trajectory_terminal(tmp_path,"A",sha256(b"test atom input").hexdigest(),launch,time.monotonic()+60)
    binding=SimpleNamespace(pending={})
    def handler(name,args,task_id):
        key=next(iter(binding.pending))
        reply=terminal.dispatch(key,args["command"],timeout=args["timeout"])
        assert terminal.dispatch(key,args["command"],timeout=args["timeout"])==reply
        return json.dumps(reply)
    if route=="missing":
        prep,submit=commands_for("deferred")[-2:]
        terminal.dispatch("prep",prep,timeout=60)
        error=terminal.dispatch("missing",submit,timeout=60)
        assert error["exit_code"] and "No such file" in error["output"]
        assert launches==["analyze"] and not (tmp_path/"frames.dump").exists()
    else:
        result=dispatch_route(terminal,route,binding,handler,"fixture")
        assert result["dispatch_passed"] and launches==(["in-run"] if route=="in-run" else ["produce","analyze"])


def test_wrong_pid_and_duplicate_rank_are_not_evidence():
    sample=SimpleNamespace(tgid=7,cgroup_id=8,entry_boot_ns=11,exit_boot_ns=13,input_path=b"/output/frames.dump",
                           resolved_path=b"/output/frames.dump")
    assert matches_open(sample,7,8,10,14)
    assert not matches_open(sample,6,8,10,14)
    rows=[dict(job="101",step="0",host=f"white-lion-node{4+n//2}",rank=n) for n in range(8)]
    assert rank_coverage(rows,"101")["complete"]
    rows[7]=rows[6]
    assert not rank_coverage(rows,"101")["complete"]


def test_trajectory_reader_preserves_missing_rank_and_evidence_identity():
    from src.ambit.attributed_trajectory import project_case
    from src.ambit.attributed_operations import Table
    table=Table()
    assigned=dict(id="t/c",case="c",profile="A",route="deferred")
    rank=dict(rank=0,host="white-lion-node4",pid=21,cgroup_id=55,
              opens=[dict(record=7,result=3,write=True,verified_backing=True,source_sha256="abc",
                          path="/output/frames.dump",inode=19)])
    job=dict(job="101",kind="produce",call_id="call",scheduler=True,steps=["101.0"],
             coverage={"covered":[0],"complete":False},ranks=[rank])
    row=dict(assignment="t/c",science={"passed":True},jobs=[job],case="c",route="deferred",
             dispatch_passed=False,login_complete=False,frame_bytes=5,workspace_complete=True)
    project_case(table,"t",assigned,row,0,{"plan":"plan.json","replay":"q.json"})
    coverage=table.trials["t/c"]["coverage"]["trajectory_opens"]
    assert coverage["full"] is False and "101/1" in coverage["unavailable"]
    opened,=[v for v in table.rows.values() if v["operation"]=="open"]
    assert opened["rank"]==0 and opened["target"]["inode"]==19 and opened["call"]=="call"
    with pytest.raises(ValueError):
        project_case(Table(),"t",assigned,dict(row,assignment="foreign"),0,{"plan":"p","replay":"q"})


def test_selected_filesystem_scope_requires_independent_closure():
    from src.ambit.trajectory_replay import selected_closure
    selected=("filesystem","success","process")
    sources={s:dict(stream_id=s,archive_terminal_sha256=s) for s in selected}
    stores={s:dict(stream_id=s,terminal_sha256=s) for s in sources}
    terminal=dict(raw_sources_finalized=True,setup_ready=True,budget_exceeded=False,stop_reason="requested",
                  errors=[],collector_failures={},collector_exit_codes={**dict.fromkeys(selected,0),"network-transfer":1},
                  storage=dict(errors=[],archive_publication_complete_for_closed_streams=True,
                               archive_terminal_receipts=stores,recording_readers={s:dict(forced=False,returncode=0) for s in selected}))
    assert selected_closure(terminal,sources)
    terminal["collector_exit_codes"]["filesystem"]=1
    assert not selected_closure(terminal,sources)
    terminal["collector_exit_codes"]["filesystem"]=0
    terminal["storage"]["archive_terminal_receipts"]["process"]["stream_id"]="other"
    assert not selected_closure(terminal,sources)


def test_unnamed_failed_open_blocks_attempt_count_only():
    from src.ambit.attributed_trajectory import project_case
    from src.ambit.attributed_operations import Table
    t=Table()
    a=dict(id="t/a",case="a",profile="A")
    ranks=[dict(rank=i,opens=[],unidentified_paths=[dict(result=-2)] if i==3 else []) for i in range(8)]
    job=dict(job="1",call_id="call",steps=["1.0"],kind="in-run",scheduler=True,ranks=ranks,
             coverage=dict(covered=list(range(8)),complete=True))
    r=dict(assignment="t/a",route="in-run",dispatch_passed=True,science=dict(passed=True),login_complete=True,
           jobs=[job],frame_bytes=0,workspace_complete=True)
    project_case(t,"t",a,r,0,dict(plan="p",replay="r"))
    c=t.trials["t/a"]["coverage"]
    assert c["trajectory_opens"]["full"] and c["trajectory_attempts"]["unavailable"]==["1/3"]


def test_entry_preview_refuses_substituted_checker_even_with_fresh_plan_hash():
    from pathlib import Path
    import subprocess
    import sys
    from src.ambit.trajectory_controls import SCHEMA, WORKFLOW
    repo=Path(__file__).resolve().parents[2]
    entry=(repo/"deploy/ansible/files/trajectory_entry.py").read_text()
    raw=json.dumps(dict(schema=SCHEMA,workflow=WORKFLOW,checker_sha256="0"*64)).encode()
    proc=subprocess.run([sys.executable,"-B","-c",entry,"local","preview",sha256(raw).hexdigest()],
                        cwd=repo,input=raw,capture_output=True,check=False)
    assert proc.returncode and b"wrong trajectory workflow, schema or checker" in proc.stderr


def test_missing_analysis_exposes_confirmed_failure_and_its_log(tmp_path):
    from src.ambit.hermes_scheduler_revision import finish_submission
    from src.ambit.trajectory_site import initialize, verify_output
    root=tmp_path/"case"
    initialize(root,"fixture")
    jobs=[]
    def launch(kind,attempt,end):
        assert kind=="analyze"
        work,scheduler=attempt/"work",attempt/"slurm"
        work.mkdir()
        scheduler.mkdir()
        jobs.append("41")
        with pytest.raises(FileNotFoundError) as error:
            (root/"output/frames.dump").read_bytes()
        (work/"slurm.stderr").write_text(str(error.value))
        def accounting(query,cwd,timeout):
            return dict(rc=0,stdout="41|FAILED|1:0|8|worker\n",stderr="")
        return finish_submission(dict(rc=1,stdout="41\n",stderr=""),scheduler,work,end,"A",8,accounting,
                                 lambda job:verify_output(root/"output",kind,{},scheduler))
    t=trajectory_terminal(root,"A",sha256(b"fixture").hexdigest(),launch,time.monotonic()+60)
    prepare,submit=commands_for("deferred")[-2:]
    assert t.dispatch("prep",prepare)["exit_code"]==0
    failed=t.dispatch("issued",submit)
    receipt=json.loads(failed["output"])
    assert failed["exit_code"]==1 and receipt["slurm_state"]=="FAILED" and receipt["science"]=="fail"
    assert t.dispatch("issued",submit)==failed
    log=t.dispatch("diagnose","cat job/41/stderr")
    assert log["exit_code"]==0 and "No such file" in log["output"] and "frames.dump" in log["output"]
    assert jobs==["41"] and not list((root/"output").iterdir())
