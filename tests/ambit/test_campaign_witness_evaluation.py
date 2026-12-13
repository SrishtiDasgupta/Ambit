from src.ambit.isc_campaign_witnesses import classify, login_execs, attach_witnesses
from src.ambit.isc_campaign_v4_analysis import score


def event(kind, pid, seq, **kw):
    return dict(dict(operation=kind, id=str(seq), at=seq, pid=pid, birth=1, host="login", boot="b",
                     job=None, exec_source_clean=True, uid=9, cgroup=3, attribution="unresolved", evidence={"ordinal":seq}), **kw)


def test_duplicate_requires_unique_counterpart_in_same_generation():
    a=event("exec",2,4,filename="/x",old_pid=2,attribution="unique")
    b=event("process_exec",2,5,filename="/x",old_pid=2)
    root=event("open",3,6,uid=0)
    missing=event("open",4,7,job="42",birth=None)
    classify([a,b,root,missing],9)
    assert (b["unresolved_class"],b["duplicate_of"]) == ("duplicate",a["id"])
    assert root["unresolved_class"]=="outside-scope"
    assert missing["missing_edge"]=="operation-to-process-birth"
    other=dict(b,id="second",at=8)
    classify([a,b,other],9)
    assert b["unresolved_class"]!="duplicate"


def test_exec_witness_independent_of_reader_call_and_no_reuse():
    calls={"a":{"executor_windows":[dict(host="login",boot="b",pid=2,begin=1,end=2)]}}
    records=[event("fork",2,2,creator_pid=1),event("process_exec",2,3,old_pid=2,filename="/x"),
             event("exit",2,4),event("fork",2,5,creator_pid=77),event("process_exec",2,6,old_pid=2,filename="/wrong")]
    witness=login_execs(records,calls)
    assert [r["filename"] for r in witness["a"]]==["/x"]
    unit=dict(question="Q3",unit=["a"],eligible=True,views={
        v:dict(label="resolved",value={"login_execs":images,"submissions":[]},evidence=[{"ordinal":1}])
        for v,images in (("AMBIT",["/x"]),("V4",["/wrong"]))})
    attach_witnesses([unit], witness, {}, {}, {}, {})
    verdict={r["view"]:r["outcome"] for r in score([unit])["rows"]}
    assert verdict["AMBIT"]=="correct" and verdict["V4"]=="wrong" and verdict["V3"]=="unknown"


def test_hash_and_proxy_apply_only_to_the_observed_field():
    def unit(q,key,v):
        return dict(question=q,unit=key,eligible=True,views={"AMBIT":dict(label="resolved",value=v,evidence=[{"line":1}])})
    a=unit("Q1",["17","forcing"],{"objects":[{"host":"node1","declared_paths":["/forcing"],"sha256":"old"}]})
    b=unit("Q1",["17","other"],{"paths":["/forcing"]})
    http=dict(status="retained",trailing_line_complete=True,access_log="log",rows=[
        dict(client="127.0.0.1",listener_port=18381,method="CONNECT",http_status=200,line=3)])
    c=unit("Q4",["login",None],[["127.0.0.1",18381]])
    d=unit("Q4",["node1",1],[["127.0.0.1",18381]])
    attach_witnesses([a,b,c,d],{}, {},{("node1","/forcing"):("new",{"file":"fixture"})},
                     {"login":http,"node1":http},{})
    assert [r["outcome"] for r in score([a,b,c,d])["rows"] if r["view"]=="AMBIT"]==[
        "wrong","resolved","correct","resolved"]


def test_scheduler_ownership_requires_direct_verified_launch_and_matching_submitline():
    from src.ambit.isc_campaign_witnesses import submission_witnesses
    jobs=[dict(job="18",submitline="sbatch a.sh",evidence=[{"file":"18.psv"}])]
    record=event("process_exec",31,8,filename="/usr/bin/sbatch")
    call=dict(host="login",command="sbatch a.sh",stdout="Submitted batch job 18",transcript={"line":3})
    assert submission_witnesses(jobs,{"A":call},{"A":[record]})["18"][0]=="A"
    assert not submission_witnesses(jobs,{"A":dict(call,command="cat log")},{"A":[record]})
    assert not submission_witnesses(jobs,{"A":call,"B":call},{"A":[record],"B":[record]})


def test_only_missing_edge_disqualifies_worker_inventory(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from src.ambit import isc_campaign_v4_normalize as normalizer

    job=dict(job="17",failed=False,hosts=["worker"],evidence=[])
    replay=SimpleNamespace(members={"capture-terminal.json":b"{}"},health={"success":{"status":"clean"}})
    monkeypatch.setattr(normalizer,"call_inventory",lambda *a,**kw: ({},[],None))
    monkeypatch.setattr(normalizer,"scheduler_inventory",lambda *a: ([job],{"17":[]}))
    monkeypatch.setattr(normalizer,"read_transport",lambda *a,**kw: replay)
    known=event("open",2,3,job="17",uid=39200065,host="worker",tree=dict(step="batch",evidence=[{"line":1}]),
                step=None,rank=None,path="/data/test",success=True,read=True,executor_calls=[])
    other=dict(known,id="4",tree=None,uid=0,evidence={"ordinal":4})
    monkeypatch.setattr(normalizer,"read_operations",lambda *a: ([known,other],[],[]))
    manifest=dict(files={},jobs={"17":{}},unmatched=[],archives=[dict(job="17",host="worker",path="fake",sha256="test")])
    for uid, expected in ((0,"resolved"),(39200065,"unknown")):
        other["uid"]=uid
        result=normalizer.normalize(tmp_path,manifest)
        assert len(result["operations"])==2
        q5,=[r for r in score(result["question_units"])["rows"] if r["view"]=="AMBIT" and r["question"]=="Q5"]
        assert q5["label"]==expected
