from src.ambit.isc_campaign_q2_clock import synchronized_projection


def test_worker_mutation_is_ordered_across_hosts_only_with_disjoint_clock_bounds():
    calls = {k: dict(dispatch_ns=t, returned_ns=t+2, host="login", boot="login-boot",
                     stdout=f"Submitted batch job {job}", command="sbatch test")
             for k, t, job in [("A", 10, 1), ("B", 15, 2)]}
    launch = [dict(operation="exec", host="login", boot="login-boot", at=t+1, job=None,
                   filename="/usr/bin/sbatch", executor_calls=[k]) for k,t in [("A",10),("B",15)]]
    anchors = [dict(operation="exec", host=h, boot=h, at=1, job=j,
                    realtime_min_ns=1001, realtime_max_ns=1002) for h,j in [("w1","1"),("w2","2")]]
    base = dict(regular=True, operation="open", success=True, read=False, write=True, mutation=True, flags=577,
                host_path="/project/x", shared_path=True, evidence={"ordinal":1})
    writer = dict(base, host="w1", boot="w1", at=30, returned_at=31, job="1", id="w")
    reader = dict(base, host="w2", boot="w2", at=40, returned_at=41, job="2", id="r",
                  read=True, write=False, mutation=False, flags=0)
    def clock(ops):
        return synchronized_projection(calls, launch + ops, {"1","2"})["pairs"]
    pair, = clock(anchors+[writer,reader])
    assert pair["latest_observed_producer"] and pair["byte_consumption"] == "unknown"
    unknown, = clock(anchors+[writer,dict(reader,regular=None)])
    assert unknown["ordered_path_match"] and not unknown["latest_observed_producer"]
    pair, = clock([writer, reader])
    assert not pair["ordered"]
    assert clock(anchors+[writer,dict(reader,shared_path=False)]) == []
    assert clock(anchors+[writer,dict(reader,read=False)]) == []
