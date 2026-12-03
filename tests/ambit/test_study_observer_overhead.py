from copy import deepcopy

from src.ambit.study_observer_overhead import analyze


def fixture():
    design = {"route": "B/login-fetch", "stage": "rf914", "hosts": ["login", "n4", "n5", "n6", "n7"],
              "arms": [{"id": name, "pair": pair, "mode": mode}
                       for name, pair, mode in (("a", 1, "ON"), ("b", 1, "OFF"),
                                                ("c", 2, "OFF"), ("d", 2, "ON"))]}
    arms = []
    for index, (arm, seconds) in enumerate(zip(design["arms"], [10, 10, 20, 15]), 1):
        job = str(index)
        mode = arm["mode"]
        arms.append(dict(arm, route=design["route"], stage=design["stage"], job=job,
                         accepted_jobs=[job], science="pass", route_verified=True, policy_verified=True,
                         state={host: mode for host in design["hosts"]},
                         restored={host: True for host in design["hosts"]},
                         timer={"job": job, "host": "n4", "clock": "CLOCK_MONOTONIC",
                                "boundary": "foreground-scientific-step-including-launch",
                                "start_ns": 10, "stop_ns": 10 + seconds * 10**9}))
    return design, arms


def test_signed_unrounded_pair_differences():
    design, arms = fixture()
    result = analyze(design, arms)
    assert [(p["difference_ns"], p["percent"]) for p in result["pairs"]] == [(0, 0), (-5 * 10**9, -25)]
    modified = deepcopy(arms)
    modified[0]["timer"]["stop_ns"] += 1
    assert analyze(design, modified)["pairs"][0]["difference_ns"] == 1


def test_wrong_job_route_missing_timer_or_order_withholds_pair():
    design, arms = fixture()
    for change in ({"job": "99"}, {"route": "worker-fetch"}, {"timer": None}, {"mode": "OFF"}):
        modified = [dict(arms[0], **change), *arms[1:]]
        assert analyze(design, modified)["pairs"][0]["difference_ns"] is None
    assert analyze(design, [arms[1], arms[0], *arms[2:]])["pairs"][0]["difference_ns"] is None


def test_missing_attempts_stay_visible():
    design, arms = fixture()
    result = analyze(design, arms[:1])
    assert [arm["id"] for arm in result["arms"]] == list("abcd")
    assert result["arms"][1]["status"] == "unstarted"
    assert all(pair["difference_ns"] is None for pair in result["pairs"])
