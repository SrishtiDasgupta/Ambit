from dataclasses import replace

from src.ambit.isc_scope_acceptance import (
    DEST, archive_closure, canonical_answers, canonical_bytes, evaluate_outcomes, historical, outcome_table,
    raw_differences,
)
from src.ambit.isc_scope_escape import ScopeProbe, classify


def test_claim_audit_uses_pinned_historical_answers():
    rows,pins=historical()
    values={(r["scenario"],r["question"],r["view"]):r["counts"] for r in outcome_table(rows)}
    for scenario,question in (("S1","Q1"),("S2","Q1"),("S2b","Q1"),("S4","Q3")):
        assert values[scenario,question,"V4"]=={"wrong":5}
        assert values[scenario,question,"AMBIT"]=={"correct":5}
    assert values["S3","Q3","V4"]=={"unknown":5}
    assert values["S3","Q3","AMBIT"]=={"correct":5}
    assert (DEST/"frozen_outcomes.json").read_bytes()==canonical_bytes(dict(
        schema="ambit.isc-scope-expected-outcomes/v1",inputs_sha256=pins,outcomes=outcome_table(rows)))


def test_archive_closure_checks_each_declared_host_and_source():
    digest="b"*64
    expect={"login":{"success"},"worker":{"process"}}
    storage=dict(archive_publication_complete_for_closed_streams=True,errors=[],
                 archive_terminal_receipts={"success":{"terminal_sha256":digest,"stream_id":"x"}},
                 streams={"success":{"storage_terminal_sha256":digest,"stream_id":"x","status":"eof","pending_bytes":0}})
    have={"login":{"terminal":{"storage":storage}}}
    assert archive_closure(expect,have)==[dict(host="worker",issue="missing host capture")]
    storage["archive_terminal_receipts"]["success"]={}
    assert archive_closure({"login":{"success"}},have)==[dict(
        host="login",channel="success",issue="missing valid archive terminal")]


def test_missing_terminal_blocks_scenario_with_matching_outcomes():
    rows, _ = historical()
    before = [row for row in rows if row["scenario"] == "s1"]
    fresh = [dict(row, run_id=row["run_id"].replace(row["run_id"].split("/")[0], "scoped")) for row in before]
    required = {row["run_id"]: {"login": {"success"}} for row in fresh}
    result = evaluate_outcomes(before, fresh, kind="S1", expected=required, captures={})
    assert result["outcomes_match"]
    assert not result["primary_pass"]
    assert {row["run_id"] for row in result["delivery_failures"]} == set(required)


def test_scenario_requires_worker_binding_coverage_even_with_matching_outcomes():
    rows, _ = historical()
    before = [row for row in rows if row["scenario"] == "s1"]
    fresh = [dict(row, run_id="scoped/" + row["run_id"].rsplit("/", 1)[-1]) for row in before]
    required = {row["run_id"]: {"white-lion-node4": {"success"}} for row in fresh}
    result = evaluate_outcomes(before, fresh, kind="S1", expected=required, captures={})
    assert result["outcomes_match"]
    assert not result["primary_pass"]
    assert set(result["worker_binding_audit"]) == set(required)
    assert all(not row["accepted"] for row in result["worker_binding_audit"].values())


def test_canonical_mappings_do_not_erase_raw_differences():
    row=dict(scenario="S3",question="Q3",view="AMBIT",run_id="baseline/s3-01",unit="controller-submit",
             score="correct",label="resolved",value=["123","124"],evidence={"path":"old"})
    fresh=dict(row,run_id="fresh/s3-01",value=["400","401"],evidence={"path":"new"})
    before={row["run_id"]:dict(jobs={"123":"parent","124":"child"},processes={},timestamp_origins_ns={})}
    after={fresh["run_id"]:dict(jobs={"400":"parent","401":"child"},processes={},timestamp_origins_ns={})}
    assert canonical_bytes(canonical_answers([row],before))==canonical_bytes(canonical_answers([fresh],after))
    assert {item["pointer"] for item in raw_differences(row,fresh)}=={"/run_id","/value/0","/value/1","/evidence/path"}


def test_canonical_answer_units_use_rank_and_day_with_ordered_semantic_keys():
    def answer(job, pid, time, reverse):
        units = [
            dict(unit=f"{job}/0/{rank}/{day}", rank=rank, day=day, label="resolved", score="correct",
                 value={"job_id": job, "pid": pid, "start_boot_ns": time + rank, "sha256": str(pid)})
            for rank, day in ((0, "2023-05-01"), (1, "2023-05-02"))
        ]
        if reverse:
            units.reverse()
        row = dict(scenario="S1", question="Q1", view="AMBIT", run_id="s1-01", score="correct",
                   label="resolved", value=[unit["value"] for unit in units], units=units)
        roles = {"s1-01": dict(jobs={job:"worker"}, processes={str(pid):"application"},
                             timestamp_origins_ns={"start_boot_ns": time})}
        return canonical_answers([row], roles)

    before = answer("123", 10, 100, False)
    after = answer("124", 20, 200, True)
    assert canonical_bytes(before) == canonical_bytes(after)
    assert "worker/payload/rank=0/day=2023-05-01" in before["S1/01/AMBIT/Q1/aggregate"]["units"]


def test_escape_flags_need_an_observed_dispatch_and_independent_effect():
    probe=ScopeProbe("ssh","scope-x-123","/ambit/test",True,"/system.slice/ssh.service",True,True)
    result=lambda p,fetch=(),execs=():classify(p,captured_fetch_tokens=fetch,observed_execs=execs)["status"]
    assert result(probe)=="silent-miss"
    assert result(probe,execs=[("ssh",("localhost","scope-x-123"))])=="flagged-leaving-scope"
    assert result(probe,fetch=["scope-x-123"])=="out-of-scope-capture"
    assert result(replace(probe,output_verified=False))=="failed-control"
    assert result(replace(probe,method="setsid",workload_cgroup="/ambit/test"),fetch=["scope-x-123"])=="captured"
