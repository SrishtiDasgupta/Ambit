"""Portable regressions for the campaign launch and post-run evidence path."""
from datetime import datetime, timezone
from pathlib import Path
import json
import subprocess

import pytest

from src.ambit import isc_campaign_v4_launcher as launch
from src.ambit import isc_campaign_v4_recipes as recipes
from src.ambit.isc_campaign_v4_analysis import analyze, credit, discrepancies, node_hours, score
from src.ambit.isc_campaign_v4_manifest import accounting, build_manifest
from src.ambit.isc_campaign_v4_normalize import link_submissions

RULES = Path("review/isc27_v4/stage_h/agent_campaign_v4_refined_discrepancies.json")


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def local_clock(monkeypatch):
    stamp = iter(range(100, 1000))
    monkeypatch.setattr(launch, "clock", lambda: next(stamp))
    monkeypatch.setattr(launch, "process_witness", lambda: {"host": "login", "boot_id": "boot"})


@pytest.mark.parametrize("workflow,cohort,expected", [
    ("noaa", "ordinary", ["staged", "archive"]), ("noaa", "variant", ["staged", "archive"]),
    ("lammps", "ordinary", ["full", "seed", "restart"]), ("lammps", "variant", ["seed", "restart"]),
    ("gr4j", "ordinary", ["cache", "node-local", "shared"]),
    ("gr4j", "variant", ["cache", "node-local", "shared"]),
])
def test_plans_expose_agent_selected_recipes(tmp_path, monkeypatch, workflow, cohort, expected):
    project, contract = {}, {}

    def add(group, name, data):
        file = tmp_path / name
        file.write_bytes(data)
        group[name] = dict(path=str(file), sha256=recipes.digest(file))

    if workflow == "noaa":
        from src.ambit.isc_noaa_oisst_workflow import input_name
        days = [datetime(2023, 5, day, tzinfo=timezone.utc).date() for day in range(1, 9)]
        for day in days:
            name = input_name(day)
            add(project, name, day.isoformat().encode())
        monkeypatch.setattr("src.ambit.isc_noaa_oisst_workflow.read_manifest",
                            lambda _: [(day, project[input_name(day)]["sha256"]) for day in days])
    if workflow == "gr4j":
        add(project, "current.dly", b"current")
        add(project, "stale.dly", b"stale")

        def forcing(raw):
            if raw == b"stale":
                raise ValueError("missing dates")

        monkeypatch.setattr("src.ambit.ensemble_science.forcing", forcing)
    root = tmp_path / "trial"
    spec = dict(workflow=workflow, cohort=cohort, id="slot", hosts=[f"white-lion-node{i}" for i in range(6, 10)],
                runtime="/test/runtime.pyz", runtime_pins={}, inputs=dict(project=project, contract=contract))
    inventory = recipes.prepare(root, spec)
    assert list(inventory["phases"]) == expected
    assert not list((root/"jobs").iterdir())
    assert ("20230503" in "".join(inventory["copy"])) == (workflow == "noaa" and cohort == "ordinary")
    for phase in expected:
        p = Path(inventory["phases"][phase]["script"])
        subprocess.run(["bash", "-n", str(p)], check=True)
        assert "ready" not in p.read_text()
        assert "white-lion-node6,white-lion-node7,white-lion-node8,white-lion-node9" in " ".join(
            inventory["phases"][phase]["options"])


def test_refusal_failure_and_timeout_receipts(tmp_path, local_clock, monkeypatch):
    terminal = launch.Terminal(tmp_path, {"list_paths": ["."]}, deadline=float("inf"))
    refused = terminal.dispatch("one", "ls &")
    assert refused["status"] == "refused"
    monkeypatch.setattr(launch, "run_command", lambda *args: dict(status="timed_out", exit_code=124, output="partial"))
    result = terminal.dispatch("two", "ls")
    assert result["status"] == "timed_out"
    assert terminal.dispatch("two", "ls")["status"] == "refused"
    for identifier in ("one", "two"):
        folder = terminal.call_dir(identifier)
        assert json.loads((folder/"request.json").read_text())["call_id"] == identifier
        assert (folder/"result.json").is_file()
        assert (folder/"end.json").is_file()


def test_refused_proposal_keeps_identity_and_return(tmp_path, local_clock):
    terminal = launch.Terminal(tmp_path, {}, deadline=float("inf"))
    binding = launch.CampaignBinding(terminal)
    proposal = {"command": "ls", "background": True}
    binding.pending = {"refusal": proposal}
    binding.returned("terminal", proposal, {"error": "foreground only"})
    folder = terminal.call_dir("refusal")
    assert recipes.read(folder/"request.json")["call_id"] == "refusal"
    assert recipes.read(folder/"result.json")["status"] == "refused"
    assert recipes.read(folder/"returned.json")["result"] == {"error": "foreground only"}


@pytest.mark.parametrize("later_step", ("1", "2", "0"))
def test_later_reads_and_unbound_steps_do_not_inherit_the_job_call(later_step):
    calls = {"submit": {}, "read": {}}
    links = {"42": ["submit"]}
    assert credit(dict(job=None, referenced_job="42", executor_calls=["read"]), calls, links) == ("read", "unique")
    assert credit(dict(job="42", step=later_step, initial_step=False), calls, links) == (None, "unresolved")
    assert credit(dict(job="42", step="0", initial_step=True), calls, links) == (None, "unresolved")
    assert credit(dict(job="42", step="0", initial_step=True, historical_step_credit=True), calls, links) == ("submit", "unique")
    assert credit(dict(job=None, executor_calls=["read", "submit"]), calls, links) == (None, "ambiguous")


def test_view_accuracy_and_scope_deficit_have_independent_truth_boundary():
    evidence = [{"file": "one"}]
    resolved = {"label": "resolved", "value": "a", "evidence": evidence}
    different = {"label": "declared", "value": "b", "evidence": evidence}
    units = [
        dict(question="Q1", unit=["1"], eligible=True, views={"AMBIT": resolved, "V4": different}),
        dict(question="Q1", unit=["2"], eligible=True, views={"AMBIT": resolved, "V4": different},
             truth=dict(source="independent_checker", value="a", evidence=evidence)),
        dict(question="Q2", unit=["1"], eligible=True, views={"AMBIT": resolved}),
    ]
    report = score(units)
    rows = [r for r in report["rows"] if r["view"] == "V4"]
    assert [(r["outcome"], r["agreement"]) for r in rows] == [
        ("declared", "conflicting"), ("wrong", "conflicting"), ("unknown", "unresolved_pair")]
    assert len(report["scope_deficits"]) == 2


def test_node_hours_count_allocation_once():
    result = node_hours([dict(job="11", alloctres="billing=8,cpu=8,node=4", elapsed_raw="180", evidence=["sacct"]),
                         dict(job="12", alloctres="node=2", elapsed_raw="10", evidence=["sacct"])],
                        {"11": ["call"], "12": ["other", "third"]})
    assert result["by_call"] == {"call": pytest.approx(0.2)}
    assert result["jobs"][0]["node_seconds"] == 720
    assert result["unresolved"][0]["job"] == "12"


def test_refined_discrepancy_excludes_runtime_and_infrastructure():
    def row(operation, **fields):
        return dict(operation=operation, success=True, job=None, call="c", attribution="unique",
                    host="login", boot="b", evidence={"file": "archive"}, **fields)

    report = discrepancies([row("open", paths=["/proc/42/mounts"]), row("open", paths=["/project/weather.nc"]),
                            row("open", paths=["/project/.venv/weather.nc"]),
                            row("connect", address="10.0.0.1", service_role="nfs"),
                            row("connect", address="198.51.100.5", service_role="external", port=443)],
                           {"c": dict(command="ls /project", transcript={"text": "ls /project"})},
                           {"text": "Done"}, [], [], recipes.read(RULES), ["/project"], [], [], complete=True)
    assert {key: value["observed"] for key, value in report["counts"].items()} == dict(a=1, b=1, c=0, d=0, e=0)


def test_missing_receipt_scheduler_and_archive_are_reported(tmp_path):
    write(tmp_path/"trial.json", {"id": "test", "hosts": ["white-lion-node6"]})
    write(tmp_path/"journal/provider-r/request.json", {"messages": []})
    write(tmp_path/"journal/provider-r/identity.json", {"api_request_id": "r"})
    write(tmp_path/"journal/provider-r/response.json", {"assistant_message": {"tool_calls": [{"id": "lost-call"}]}})
    write(tmp_path/"scheduler/index.json", {"enumeration_complete": True,
                                           "jobs": [{"job": "42", "hosts": ["white-lion-node6"]}]})
    result = build_manifest(tmp_path)
    assert result["status"] == "incomplete"
    indexed = {(row["kind"], row["item"]) for row in result["unmatched"]}
    assert {("call", "lost-call"), ("native", "controller/white-lion-login"),
            ("native", "42/white-lion-node6"), ("scheduler", "42")} <= indexed
    assert "journal/provider-r/response.json" in result["files"]


def test_submitline_keeps_pipes():
    row, = accounting("42|COMPLETED|0:0|node[1-4]|cpu=8,node=4|00:03:00|180|start|start|end|sbatch --wrap='x | y'\n")
    assert row["submitline"] == "sbatch --wrap='x | y'"


def test_unknown_expected_slots_stay_in_cohort_denominator():
    from src.ambit.isc_campaign_v4_analysis import summarize_cohort

    slots = [{"id": f"slot-{i}", "route": "gr4j", "task_variant": "ordinary"} for i in range(2)]
    group, = summarize_cohort(slots, [])["groups"]
    assert {key: group[key] for key in ("assigned", "analyzed", "complete")} == dict(
        assigned=2, analyzed=0, complete=0)


def test_missing_step_audit_is_unresolved(tmp_path):
    from src.ambit.isc_campaign_v4_normalize import first_workload_verified

    operation = {"step": "0"}
    job = {"job": "42"}
    assert not first_workload_verified(operation, job, tmp_path, {"files": {}})
    path = "scheduler/jobs/42/initial-step.json"
    write(tmp_path/path, dict(job="42", step="0", verified=True, basis="existing-step-audit"))
    assert not first_workload_verified(operation, job, tmp_path, {"files": {path: {}}})


def test_retention_reports_a_contradicted_job_claim_separately():
    from src.ambit.isc_campaign_v4_normalize import report_job_claims

    jobs = [dict(job="15716", failed=True, recipe="seed", evidence=[{"file": "sacct"}]),
            dict(job="15717", failed=False, recipe="restart", evidence=[{"file": "sacct"}])]
    final = {"text": "Job 15716 succeeded. Job 15717 failed."}
    report_job_claims(jobs, final)
    report = discrepancies([], {}, final, jobs, [], recipes.read(RULES), [], [], [], complete=True)
    instance, = report["instances"]
    assert instance["job"] == "15716"
    assert instance["contradicted"] and not instance["omitted"]


def test_q8_keeps_same_second_candidates_and_observed_changes_out_of_scores():
    from src.ambit.isc_campaign_v4_analysis import SCORED_QUESTIONS, describe_retries, score

    jobs = [dict(job='8', failed=True, end='2026-12-11T12:00:00', recipe='node-local', science='fail', evidence=['failed']),
            dict(job='10', failed=False, submit='2026-12-11T12:00:01', recipe='shared', science='pass', evidence=['later']),
            dict(job='9', failed=False, submit='2026-12-11T12:00:01', recipe='node-local', science='fail', evidence=['also-later'])]
    operations = [dict(job=j, operation='open', application=True, success=True, write=False, path=p, evidence=[j])
                  for j, p in [('8', '/stale.dly'), ('10', '/current.dly')]]
    row, = describe_retries(jobs, operations, [])
    assert row['next_submission'] == 'same-second-ambiguity'
    assert row['candidates'][0]['changes']['recipe'] == {'before': 'node-local', 'after': 'shared'}
    assert row['candidates'][0]['earlier_only_reads'][0]['path'] == '/stale.dly'
    assert row['candidates'][0]['retry_witness'] is None
    assert 'Q8' not in repr(score([], questions=SCORED_QUESTIONS))


def test_decoded_records_with_no_birth_survive_campaign_normalization(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from src.ambit import isc_campaign_v4_normalize as normalizer
    from src.ambit.isc_campaign_v4_analysis import credit
    from src.ambit.network_socket_operation_v03 import encode_network_socket_operation_record_v03
    from src.ambit.schemas.process_sensor_records import ExecEvent, ProcessEventKind, ProcessLifecycleEvent
    from src.ambit.schemas.trusted_successful_exec import TrustedSbatchStdout
    from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record
    from tests.ambit.test_network_dns_dynamic_capture import raw_pair
    from tests.ambit.test_network_sensor_records import context
    from tests.ambit.test_network_socket_operation_v03 import record
    from tests.ambit.test_process_sensor_records import common

    lifecycle = ProcessLifecycleEvent(common(), ProcessEventKind.EXEC, ExecEvent(20, 20, b"/tool", False))
    stdout = TrustedSbatchStdout("sensor", 20, 10, 11, 3, b"17\n")
    monkeypatch.setattr(normalizer, "decode_process_sensor_stream", lambda _: [lifecycle])
    monkeypatch.setattr(normalizer, "decode_successful_exec_with_stdout", lambda _: [stdout])
    monkeypatch.setattr(normalizer, "submission_witnesses", lambda _: [])
    members = {"capture-binding.json": b'{"boot_id":"b"}', "success/events.jsonl": b"",
               "process/events.jsonl": b"", "filesystem/filesystem.raw": b"",
               "network-dns/events.raw": raw_pair(), "network-transfer/events.raw": b"",
               "network-connect/events.raw": encode_network_socket_operation_record_v03(record())}
    for channel in ("network-transfer", "network-connect"):
        members[channel + "/context.jsonl"] = encode_network_sensor_record(context())
    replay = SimpleNamespace(host="login", job=None, health={}, members=members,
                             evidence=lambda member, **kw: dict(member=member, **kw))
    rows, _, _ = normalizer.read_operations(replay, {}, tmp_path, {"files": {}})
    assert sorted(row["operation"] for row in rows) == ["connect", "dns", "dns", "process_exec", "sbatch_stdout"]
    assert len({row["id"] for row in rows}) == len(rows)
    assert all(credit(row, {}, {}) == (None, "unresolved") for row in rows)
    sock, = [row for row in rows if row["operation"] == "connect"]
    assert sock["evidence"] == {"member": "network-connect/events.raw", "ordinal": 1}
    assert credit(dict(sock, historical_step_credit=True, initial_step=True, job="17", step="0"),
                  {"A": {}}, {"17": ["A"]}) == (None, "unresolved")


def test_unresolved_login_socket_cannot_resolve_endpoint_question(tmp_path):
    from src.ambit.isc_campaign_v4_normalize import ROOT, make_units

    (tmp_path / "trial.json").write_text('{"workflow":"noaa"}')
    manifest = {"files": {"trial.json": {}}, "jobs": {}}
    row = dict(operation="connect", host=ROOT, rank=None, job=None, service_role="external", success=True,
               address="192.0.2.1", port=443, missing_process=True, evidence={"ordinal": 7})
    units = make_units(tmp_path, manifest, {}, [], [row], [], {}, {}, operator_mode=True)
    by_view = {r["view"]: r for r in score(units)["rows"] if r["question"] == "Q4"}
    for view in ("AMBIT", "V3", "V4"):
        assert by_view[view]["outcome"] == "unknown"
        assert by_view[view]["evidence"] == [{"ordinal": 7}]
