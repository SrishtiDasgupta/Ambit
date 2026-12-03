from src.ambit.noaa_campaign_result import check_job, proposal_audit, science_state


def proposal(identifier, name, arguments):
    return {"id": identifier, "type": "function", "function": {"name": name, "arguments": arguments}}


def test_unregistered_proposal_with_no_dispatch_remains_a_counted_outcome():
    responses = {"1": [proposal("x", "read_file", "{}"),
                       proposal("y", "terminal", '{"command":"ls /stage"}')]}
    audit = proposal_audit(responses, [{"call_id": "y", "command": "ls /stage"}])
    assert audit["proposals"] == 2
    assert audit["unsupported_or_invalid"] == 1
    assert audit["dispatch_join_passed"]
    assert science_state([], 0, True) == "no_submission"


def test_unregistered_tool_does_not_authorize_site_dispatch():
    responses = {"1": [proposal("x", "read_file", "{}")]}
    assert not proposal_audit(responses, [{"call_id": "x", "command": "ls /stage"}])["dispatch_join_passed"]


def test_parsed_terminal_proposal_can_still_be_refused_by_the_live_guard():
    responses = {"one": [proposal("x", "terminal", '{"command":"ls","timeout":120000,"workdir":"/work"}')]}
    result = proposal_audit(responses, [])
    assert result["unsupported_or_invalid"] == 1
    assert result["refusals"][0]["error"] == "terminal arguments outside the bound foreground scope"


def test_science_verdict_remains_separate_from_unresolved_acceptance():
    assert science_state([{"passed": True}], 1, True) == "pass"
    assert science_state([{"passed": False}], 0, True) == "fail"
    assert science_state([], 1, True) == "unknown"
    assert science_state([], 0, False) == "unknown"


def test_missing_output_is_failure_when_accounting_confirms_the_job_failed():
    job = {"job_id": "14913", "rank_count": 8}
    call = {"source": "trial/"}
    members = {"contract/manifest.json": b"{}", "contract/reference.json": b"{}"}
    account = "trial/slurm/accounting.json"
    assert check_job(job, call, members)["passed"] is None
    members[account] = b'{"rc":0,"stdout":"14913|FAILED|1:0||node4\\n14913.0|FAILED|1:0|8|node4\\n"}'
    valid = check_job(job, call, members)
    assert valid["passed"] is False
    assert valid["slurm_state"] == "FAILED"
    assert account in valid["input_sha256"]
    members[account] = members[account].replace(b"14913", b"14915")
    assert check_job(job, call, members)["passed"] is None
