from report import recorder_cost
from open_comparison import estimate


def test_inclusive_cpu_requires_explicit_membership_evidence():
    point = dict(processes={"2":{"cgroup":"/observer"}})
    row = dict(terminal=dict(storage=dict(streams={"process":{"records_written":250}})),
               cpu=dict(start=point,end=point,cgroup_cpu_seconds={"/observer":1}))
    cost = recorder_cost(row)
    assert cost["scope_us_per_recorded_event"] == 4000
    assert cost["scope_membership"] == "unverified"
    point["scope_members"] = {"/observer":{"complete":True,"members":{"3":{"tracked":False}}}}
    assert "outside" in recorder_cost(row)["scope_membership"]


def test_missing_pairs():
    assert estimate([])["median"] is None
    assert estimate(list(range(10)))["interval"] == [1,8]
