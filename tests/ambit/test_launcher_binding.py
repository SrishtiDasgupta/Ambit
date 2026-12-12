from src.ambit.isc_launcher_binding import decide_owner, library_guard


def test_receipt_does_not_remove_other_possible_creators():
    assert decide_owner(["exec-A", "exec-B"], ["exec-A"], complete=True,
                        guarded={"exec-A": "pass"})["status"] == "ambiguous"


def test_duplicate_snapshot_and_duplicate_receipt_are_one_creator():
    assert decide_owner(["exec-B"] * 2, ["exec-B"] * 2, complete=True,
                        guarded={"exec-B": "pass"})["exec"] == "exec-B"


def test_swapped_missing_or_incomplete_witness_never_assigns():
    for receipt, complete in [(["exec-B"], True), ([], True), (["exec-A"], False)]:
        assert decide_owner(["exec-A"], receipt, complete=complete, guarded={"exec-A": "pass"}).get("exec") is None


def test_guard_uses_objects_across_aliases_and_fails_closed():
    identity = (1, 2, 34)
    trusted = {identity: "site-library"}
    assert library_guard([identity, identity], trusted, complete=True) == "pass"
    assert library_guard([identity, (1, 2, 35)], trusted, complete=True) == "unclassified-open"
    assert library_guard([identity], trusted, complete=False) == "incomplete-opens"
    assert library_guard([None], trusted, complete=True) == "unclassified-open"
    assert library_guard([(1, 2, 35)], {(1, 2, 35): "outside-library"}, complete=True) == "outside-library"


def test_external_step_compares_step_host_pid_independently_of_allocation_creator():
    from src.ambit.isc_launcher_binding import scheduler_creator
    row = dict(job=19, step=1,
               job_snapshot=dict(rc=0, stdout="JobId=19 UserId=u(7) AllocNode:Sid=login:137"),
               step_snapshot=dict(rc=0, stdout="StepId=19.1 UserId=u(7) SrunHost:Pid=worker:41"))
    assert scheduler_creator(row, "step", 7) == ("worker", 41)
    assert scheduler_creator(row, "allocation", 7) == ("login", 137)
    row["step_snapshot"]["stdout"] += " SrunHost:Pid=other:42"
    assert scheduler_creator(row, "step", 7) is None


def test_guard_rejects_stale_or_different_host_catalog():
    from src.ambit.isc_launcher_binding import guard_generation
    catalog = dict(host="n1",boot="boot",objects={"alias": dict(status="verified",kind="site-library",
                                                              ctime_ns=49,object=[8,1,77])})
    opens = [dict(object=[8,1,77],path="/unrelated/name")]
    assert guard_generation(opens,catalog,host="n1",boot="boot",exec_realtime_min_ns=50,complete=True) == "pass"
    assert guard_generation(opens,catalog,host="n1",boot="boot",exec_realtime_min_ns=49,complete=True) == "unclassified-open"
    assert guard_generation(opens,catalog,host="n2",boot="boot",exec_realtime_min_ns=50,complete=True) == "missing-host-inventory"


def test_receipt_requires_same_exec_at_kernel_send_and_receiver_inspection():
    from src.ambit.isc_launcher_binding import matching_sender
    identity = dict(host="node",boot="boot",pid=10,uid=7,sid=9,pidns=1,executable=[8,1,1])
    row = dict(identity, start=30, stop=90, latest=1030, filename="/usr/bin/srun",truncated=False, complete=True)
    receipt = dict(identity, status="received", launcher="srun",sent_realtime_ns=1031,received_ns=50)
    assert matching_sender(receipt,[row]) == [row]
    assert matching_sender(dict(receipt,sent_realtime_ns=1029),[row]) == []
    assert matching_sender(dict(receipt,received_ns=90),[row]) == []


def test_external_step_call_overrides_allocation_only_within_ambit():
    from src.ambit.isc_campaign_v4_analysis import credit
    op = dict(job="42",tree={"step":"1"},launcher_step_calls=["B"])
    calls = {"A":{}, "B":{}}
    assert credit(op,calls,{"42":["A"]}) == ("B","unique")
    assert credit(op,calls,{"42":["A"]},launcher_evidence=False) == ("A","unique")
    assert credit(dict(op,launcher_step_calls=[]),calls,{"42":["A"]}) == (None,"unresolved")


def test_numbered_step_child_inherits_verified_step_creator_and_unknown_stays_unknown():
    from src.ambit.isc_campaign_v4_normalize import submission_owners
    op = dict(verified_job_scope="20",tree={"step":"2"},launcher_step_calls=["B"])
    assert submission_owners({"21":("20",op)},{"20":["outside"]},strict_tree=True,
                             allocation_seeds={"20":["A"]}) == {"20":["A"],"21":["B"]}
    assert submission_owners({"21":("20",dict(op,launcher_step_calls=[]))},{"20":[]},
                             strict_tree=True, allocation_seeds={"20":["A"]}) == {"20":["A"]}


def test_step_rejects_mismatched_uid_and_corrupted_parent_snapshot():
    from src.ambit.isc_launcher_binding import scheduler_creator
    row=dict(job=1,step=0,job_snapshot=dict(rc=0,stdout="JobId=1 UserId=u(7)"),
             step_snapshot=dict(rc=0,stdout="StepId=1.0 SrunHost:Pid=login:14"))
    assert scheduler_creator(row,"step",7) is None
    row["job_snapshot"]["stdout"] += " AllocNode:Sid=login:12"
    assert scheduler_creator(row,"step",8) is None


def test_launcher_lifetime_cannot_extend_to_exec_after_pid_reuse():
    from src.ambit.isc_launcher_replay import image_end
    assert image_end(80, [100]) == 80
    assert image_end(80, [60, 70]) == 60
    assert image_end(None, []) is None
