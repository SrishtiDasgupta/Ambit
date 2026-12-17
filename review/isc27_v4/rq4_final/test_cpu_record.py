from cpu_record import counters

def test_shared_group_and_reused_pid():
    def sample(usage, ticks, started):
        return dict(groups={"/shared":dict(inode=18,cpu_stat=dict(usage_usec=usage))},
            ticks_per_second=100,processes={"100":dict(role="collector",ticks=ticks,start_ticks=7),
                                            "101":dict(role="storage",ticks=ticks,start_ticks=started)})
    result=counters(sample(3000000,21,4),sample(4000000,71,22))
    assert result["cgroup_cpu_seconds"]=={"/shared":1}
    assert result["matched_process_cpu_seconds"]=={"collector":0.5}
    assert result["unmatched_pids"]==["101"]
