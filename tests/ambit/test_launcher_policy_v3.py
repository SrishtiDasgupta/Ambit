from src.ambit.isc_launcher_binding import resolve_launchers
from src.ambit.isc_launcher_guard import V3_POLICY, ownership_guard


def test_v3_requires_witnessed_exit_and_open_guard_independently_of_environment():
    clean = {"status": "pass"}
    assert ownership_guard({"complete": True}, clean, V3_POLICY) == "missing-launcher-exit"
    assert ownership_guard({"complete": True, "exit_sequence": 11}, clean, V3_POLICY) == "pass"
    assert ownership_guard({"exit_sequence": 11}, {"status":"unclassified-open"}, V3_POLICY) == "unclassified-open"


def test_v3_salloc_with_nested_step_and_competing_unbound_launcher():
    identity = dict(host="n", boot="b", uid=7, sid=40, pidns=2, executable=[8,1,1])
    def launcher(name, pid, start, ancestry):
        return dict(identity, id=name, pid=pid, filename="/usr/bin/"+name, earliest=101, latest=102,
                    start=start, stop=90, complete=True, exit_sequence=pid, truncated=False,
                    ancestry=ancestry, opens=[{"object":[8,1,8]}])
    parent = launcher("salloc", 41, 10, [(41,8,10),(40,4,8)])
    child = launcher("srun", 42, 40, [(42,35,40),(41,8,35),(40,4,8)])
    def receipt(name, pid, step, when):
        return dict(identity, kind="allocation" if name=="salloc" else "step", launcher=name,
                    job=9, step=step, pid=pid, status="received", received_ns=when, sent_realtime_ns=105,
                    job_snapshot=dict(rc=0,end=when+2,stdout="JobId=9 UserId=u(7) AllocNode:Sid=n:40"),
                    step_snapshot=dict(rc=0,stdout="StepId=9.0 SrunHost:Pid=n:42"))
    receipts=[receipt("salloc",41,0xfffffffe,20),receipt("srun",42,0,50)]
    catalogs={("n","b"):dict(host="n",boot="b",objects={"lib":dict(status="verified",kind="site-library",
               object=[8,1,8],ctime_ns=1)})}
    catalogs["n","b"]["site_prefix_catalogs"] = [dict(tag="trial", captured_boot_ns=5, identities=[[8,1,8]])]
    calls={"A":dict(executor_windows=[dict(host="n",boot="b",pid=40,begin=1,end=6)])}
    audit={("n","b",40,"9"):dict(complete=True,evidence="closed native session",possible_execs=[])}
    def decide(images, events=receipts):
        return resolve_launchers(images, events, catalogs, calls, audit, uid=7, prospective=True, policy=V3_POLICY)
    allocations,steps,_,_=decide([parent,child])
    assert allocations == {"9":["A"]} and steps == {("9","0"):["A"]}
    extra=dict(child,id="unbound",pid=43,ancestry=[])
    assert decide([parent,child,extra])[0] == {}
    assert decide([parent,dict(child,ancestry=[(42,35,40)])])[0] == {}
    assert decide([dict(parent,exit_sequence=None),child])[0] == {}
    assert decide([parent,child], receipts[1:])[0] == {}
    # Two authenticated step senders in one session prove their respective steps.
    # Neither sender proves which allocation it created.
    other = dict(child, id="second", pid=43, ancestry=[(43,35,40),(40,4,35)])
    second = dict(receipts[1], job=10, pid=43,
                  job_snapshot=dict(rc=0, end=52, stdout="JobId=10 UserId=u(7) AllocNode:Sid=n:40"),
                  step_snapshot=dict(rc=0, stdout="StepId=10.0 SrunHost:Pid=n:43"))
    audit["n","b",40,"10"] = audit["n","b",40,"9"]
    allocations, steps, decisions, _ = decide([child,other], [receipts[1],second])
    assert not allocations and set(steps) == {("9","0"),("10","0")}
    assert [d["status"] for d in decisions if d["edge"]=="allocation"] == ["ambiguous","ambiguous"]


def test_reader_selection_preserves_frozen_trials_and_rejects_bad_declarations():
    import pytest
    from src.ambit.isc_launcher_guard import POLICY, reader_policy
    assert reader_policy({}) is None
    startup = {"launcher_binding_policy": POLICY}
    assert reader_policy(startup) == POLICY
    assert reader_policy(dict(startup, reader_policy=V3_POLICY)) == V3_POLICY
    for declaration in (dict(startup, reader_policy=None), {"reader_policy": V3_POLICY},
                        {"launcher_binding_policy": V3_POLICY}):
        with pytest.raises(ValueError):
            reader_policy(declaration)
