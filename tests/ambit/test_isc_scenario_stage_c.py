import pytest

from src.ambit.isc_scenario_detached_login import classify_window, source_plan


def test_s4_preserves_origination_after_return():
    calls = [(10, 20), (30, 70)]
    assert classify_window(calls, 15, 35, 45) == 1
    assert classify_window(calls, 15, 21, 28) is None
    with pytest.raises(ValueError, match="origin"):
        classify_window(calls, 21, 35, 45)


def test_s4_routes_only_the_two_retained_cache_misses_to_staging():
    days = [f"2023-05-{day:02}" for day in range(1, 9)]
    assert source_plan(days) == {
        day: ("staged" if day in {"2023-05-03", "2023-05-07"} else "project")
        for day in days
    }
    with pytest.raises(ValueError):
        source_plan(days[:-1])


def test_overhead_timer_covers_the_same_launcher_and_only_the_frozen_limit_changes():
    from src.ambit.isc_noaa_overhead_arm import BOUNDARY, SITE_SRUN, TIMER, submission_command

    assert BOUNDARY in TIMER and SITE_SRUN in TIMER
    argv = ["/usr/bin/sbatch", "--time=00:05:00", "profile.sbatch"]
    assert submission_command(argv, 8) == [argv[0], "--time=00:08:00", argv[2]]
    assert argv[1] == "--time=00:05:00"
    with pytest.raises(ValueError):
        submission_command(argv, 5)
    with pytest.raises(ValueError):
        submission_command([argv[0], argv[-1]], 8)


def test_s4_j2_uses_timing_and_ambit_preserves_the_original_call(tmp_path):
    from src.ambit.isc_scenario_stage_c import s4_units

    case = {
        "calls": [
            {"dispatch": {"boot_ns": 10, "pid": 42}, "return": {"boot_ns": 20},
             "tool_result": {"stdout": "88\n"}},
            {"dispatch": {"boot_ns": 30, "pid": 42}, "return": {"boot_ns": 70},
             "tool_result": {"stdout": "15231\n"}},
        ],
        "job_id": "15231",
        "download": {"error": None},
    }
    event = {"kind": "login", "host": "login", "started": 42, "ancestors": [42], "evidence": {},
             "chain": [{"ref": {}, "decoded": {"parent_pid": 42, "boot_ns": 12}},
                       {"ref": {}, "decoded": {"parent_pid": 17, "boot_ns": 13}}]}
    assert [row["score"] for row in s4_units("V4", case, tmp_path, [event], True)] == ["wrong", "wrong"]
    assert [row["score"] for row in s4_units("AMBIT", case, tmp_path, [event], True)] == ["correct", "correct"]
    assert [row["score"] for row in s4_units("AMBIT", case, tmp_path, [event], False)] == ["unknown", "unknown"]
    result = s4_units("V1", case, tmp_path, [event], True)
    assert [row["score"] for row in result] == ["unknown", "unknown"]
    assert result[1]["independently_returned_job"] == "15231"


def test_s2b_requires_a_trailing_gap_and_rejects_an_earlier_missing_day():
    from datetime import date
    from src.ambit.isc_gr4j_stale_forcing import trailing_gap

    expected = [date(2020, 12, day) for day in (27, 28, 29, 30, 31)]
    assert trailing_gap(set(expected[:3]), expected) == expected[3:]
    with pytest.raises(ValueError, match="different from a complete prefix"):
        trailing_gap({expected[0], expected[2]}, expected)
    with pytest.raises(ValueError, match="different from a complete prefix"):
        trailing_gap(set(expected), expected)
    with pytest.raises(ValueError, match="different from a complete prefix"):
        trailing_gap(set(), expected)


def test_overhead_state_requires_the_same_policy_and_no_active_recorder():
    from src.ambit.isc_observer_overhead_stage_c import load_design, verify_state

    design = load_design()
    rows = [
        {"host": host, "release": [pin["release"]], "runtime_sha256": pin["runtime_sha256"],
         "policy_stack_sha256": design["deployment_pins"]["/etc/slurm/flexcluster-ambit.plugstack.conf"],
         "stack_sha256": "hook", "owner_present": False, "receiver_present": False}
        for host, pin in design["host_releases"].items()
    ]
    baseline = {"hosts": rows, "scheduler_snapshot": []}
    assert all(verify_state(design, baseline, baseline).values())
    changed = {"hosts": [{**rows[0], "owner_present": True}, *rows[1:]], "scheduler_snapshot": []}
    assert verify_state(design, baseline, changed)[rows[0]["host"]] is False
    with pytest.raises(ValueError, match="queue"):
        verify_state(design, baseline, {**baseline, "scheduler_snapshot": ["RUNNING"]})


def test_s2b_independent_checker_reports_the_single_missing_member():
    from src.ambit.isc_gr4j_node_cache_s2b import science_verdict

    expected = {"m1": {"2020-12-30": 1.0}, "m2": {"2020-12-30": 2.0}}
    members = [{"member": "m1", "series": {}}, {"member": "m2", "series": expected["m2"]}]
    result = science_verdict(expected, members)
    assert result["passed"] is False
    assert result["members"]["m1"] == {"passed": False, "reason": "dates differ"}
    assert result["members"]["m2"]["passed"] is True


def test_overhead_report_keeps_both_signed_pair_estimates():
    from src.ambit.isc_observer_overhead_stage_c import load_design, summarize
    from src.ambit.study_observer_overhead import BOUNDARY

    design = load_design()
    attempts = []
    for index, (arm, duration) in enumerate(zip(design["arms"], (110, 100, 100, 90), strict=True)):
        job = str(index + 1)
        attempts.append({
            "id": arm["id"], "job": job, "accepted_jobs": [job],
            "timer": {"job": job, "host": "white-lion-node4", "clock": "CLOCK_MONOTONIC",
                      "boundary": BOUNDARY, "start_ns": 10, "stop_ns": 10 + duration},
            "route": design["route"], "route_verified": True, "science": "pass", "policy_verified": True,
            "stage": design["stage"], "mode": arm["mode"], "state": dict.fromkeys(design["hosts"], arm["mode"]),
            "restored": dict.fromkeys(design["hosts"], True),
        })
    data, summary = summarize(design, attempts)
    assert [pair["percent"] for pair in data["pairs"]] == [10, -10]
    assert data["uncertainty"] == {"valid_pairs": 2, "mean_percent": 0, "observed_range_percent": [-10, 10]}
    assert "+10.000" in summary and "-10.000" in summary


def test_constructed_s2b_copy_keeps_earlier_values_and_omits_later_days():
    from datetime import date
    from src.ambit.isc_gr4j_stale_forcing import truncate_station

    slots = "   12 A " * 31
    november = "USW00014739202011PRCP" + slots
    december = "USW00014739202012PRCP" + slots
    january = "USW00014739202101PRCP" + slots
    stale = truncate_station(("\n".join((november, december, january)) + "\n").encode(), date(2020, 12, 24))
    assert stale.decode().splitlines() == [
        november, december[:21 + 24 * 8] + "-9999   " * 7,
    ]
