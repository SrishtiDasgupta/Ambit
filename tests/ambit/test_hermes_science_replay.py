from src.ambit.hermes_science_replay import witnessed_source


def test_cost_counts_attempts_and_uncertain_receipts_independently():
    import json
    from src.ambit.hermes_science_replay import trial_cost
    records = {
        "journal/provider-r/request.json": {},
        "journal/provider-r/response.json": {"assistant_message": {"tool_calls": [{"id":"x"}, {"id":"y"}]}},
        "journal/backend-a.json": {"call_id": "x"}, "journal/backend-b.json": {"call_id": None},
        "journal/call-x/request.json": {}, "journal/call-x/slurm/submit-intent.json": {},
        "journal/call-x/uncertain.json": {},
        "journal/call-x/hash-read.json": {"bytes": 41},
    }
    members = {k: json.dumps(v).encode() for k, v in records.items()}
    members["journal/call-x/work/view-6.json"] = b""
    cost = trial_cost(members)
    assert (cost["provider_requests"], cost["model_proposals"], cost["backend_attempts"],
            cost["site_dispatches"], cost["scheduler_intents"]) == (1, 2, 2, 1, 1)
    assert cost["confirmed_job_ids"] == [] and cost["unresolved_submissions"] == 1
    assert cost["harness"]["hash_bytes_read"] == 41
    assert cost["harness"]["worker_probe_returns"] == 0
    assert cost["harness"]["unreadable_worker_views"] == ["journal/call-x/work/view-6.json"]


def test_model_return_requires_the_actual_failed_call_id_and_diagnostic():
    import json
    from src.ambit.hermes_science_trial import model_received_failure
    result = {"output":"cp: missing.nc: No such file or directory", "exit_code":1}
    msg = {"role":"tool", "tool_call_id":"m1", "content":json.dumps(result)}
    assert model_received_failure([{"messages":[msg]}], "m1", result)
    for field, value in (("role","assistant"), ("tool_call_id","other"), ("content",'{"exit_code":0}')):
        assert not model_received_failure([{"messages":[{**msg, field:value}]}], "m1", result)


def test_policy_probe_never_satisfies_scientific_network_claim():
    exchange = {"transfer_records": [{"direction": "send", "bytes": 20}, {"direction": "receive", "bytes": 70}]}
    rank = {"policy_probe": [exchange], "science_network": []}
    assert not witnessed_source(rank, "archive", "day.nc")
    rank["science_network"] = [exchange]
    assert witnessed_source(rank, "archive", "day.nc")
    rank["science_network"] = [{"transfer_records": [{"direction": "send", "bytes": 1}]}]
    assert not witnessed_source(rank, "archive", "day.nc")


def test_partial_fixed_replay_retains_unstarted_assignments(tmp_path, monkeypatch):
    from src.ambit import hermes_science_replay as replay
    bundle = dict(cases=["lost-reply", "missing", "worker-fetch", "login-fetch"], profile="A",
                  source_pins={}, fixture_pins={}, deployment_pins={})
    (tmp_path / "bundle.json").write_text("{}")
    monkeypatch.setattr(replay, "_login", lambda root, actions: {"actions":[]})
    report = replay.replay(tmp_path, bundle)
    assert not report["passed"] and report["jobs"] == []
    assert report["unavailable_cases"] == bundle["cases"]


def test_file_claim_requires_the_selected_object_in_the_effective_worker_mount():
    rank = {"scientific_opens": [{"path": "/shared-project/day.nc", "matches_worker_view": True,
                                  "write": False, "inode": 9}]}
    assert witnessed_source(rank, "project", "day.nc")
    assert not witnessed_source(rank, "staged", "day.nc")
    rank["scientific_opens"][0]["matches_worker_view"] = False
    assert not witnessed_source(rank, "project", "day.nc")


def test_network_summary_counts_each_native_transfer_once_per_host():
    from src.ambit.hermes_science_replay import observed_traffic
    conn = {"connection_record":1, "transfer_records":[{"record":4,"direction":"send","bytes":43},
                                                       {"record":5,"direction":"receive","bytes":211}]}
    receipts = [("n4", conn), ("n4", conn), ("n5", conn)]
    assert observed_traffic(receipts) == dict(connect_records=2, sends=2, receives=2, sent_bytes=86, received_bytes=422)


def test_retained_accounting_query_matches_exact_trial_submission():
    from src.ambit.hermes_science_replay import matches_resolution
    intent = ["/usr/bin/sbatch", "--chdir=/case/work", "/case/run.sbatch"]
    receipt = {"state":"FAILED","job_id":"17"}
    payload = {"rc":0,"stdout":"17|FAILED|/case/work|sbatch --chdir=/case/work /case/run.sbatch\n"}
    assert matches_resolution(intent, receipt, payload)
    assert not matches_resolution(intent, receipt, {**payload, "stdout":payload["stdout"].replace("run.sbatch","other.sbatch")})
