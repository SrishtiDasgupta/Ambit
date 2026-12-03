from src.ambit.noaa_campaign_publication import out_of_phase_raw_transfer, phase_windows


def test_phase_windows_preserve_scheduler_and_actor_boundaries():
    policy_begin = {"observed_boottime_ns": 10, "boot_id": "boot", "pid": 12}
    policy_end = dict(policy_begin, observed_boottime_ns=20)
    science_begin = dict(policy_begin, observed_boottime_ns=30)
    science_end = dict(policy_begin, observed_boottime_ns=40)
    worker = {"process_begin": science_begin, "process_end": science_end}
    access = {"begin": policy_begin, "end": policy_end, "netns_inode": 99}
    assert phase_windows(worker, access) == {
        "policy_probe": (policy_begin, policy_end),
        "science_network": (science_begin, science_end),
    }


def test_only_exhaustively_accounted_out_of_phase_raw_events_support_proxy_scope():
    loss = dict(detail_capture_failures=1, detail_unsupported_socket_type=1,
                entry_capture_failures=0, join_misses=0, peer_resolution_misses=0)
    example = dict(family=10, type=3, protocol=58, entry_boot_ns=15)
    report = dict(health={"pending_update_failures": 1}, loss_detail=loss,
                  unsupported_summary={"total": 1, "reported": 1, "unreported": 0},
                  unsupported=[example])
    assert out_of_phase_raw_transfer(report, (10, 80), [(20, 40), (50, 60)])
    assert not out_of_phase_raw_transfer(report, (10, 80), [(15, 40)])
    assert not out_of_phase_raw_transfer(report, (10, 80), [])
    assert not out_of_phase_raw_transfer(dict(report, unsupported=[]), (10, 80), [(20, 40)])
    assert not out_of_phase_raw_transfer(dict(report, loss_detail=dict(loss, entry_capture_failures=1)),
                                         (10, 80), [(20, 40)])
    assert not out_of_phase_raw_transfer(dict(report, unsupported=[dict(example, type=1)]),
                                         (10, 80), [(20, 40)])
