import pytest

from src.ambit.ensemble_science import check, run_gr4j


@pytest.mark.parametrize("profile", "ABCD")
def test_corrected_prepare_validates_before_writing_and_preserves_grouping(tmp_path, profile):
    from hashlib import sha256
    from time import monotonic
    from src.ambit.ensemble_controls import NAME, STAGED, EnsembleTerminal

    for folder in ("project", "stage", "output", "journal"):
        (tmp_path / folder).mkdir()
    (tmp_path / "project" / NAME).write_bytes(b"weather")
    terminal = EnsembleTerminal(tmp_path, profile, sha256(b"weather").hexdigest(), None,
                                monotonic() + 60, checked_prepare=True)
    for key, operand in (("path", f"/stage/{NAME} m2"), ("member", f"{STAGED} 257.238")):
        assert terminal.dispatch(key, f"ambit-prepare group -- ensemble {operand}")["exit_code"] == 1
        assert not (terminal.evidence / "invocation-group.json").exists()
    assert terminal.dispatch("good", f"ambit-prepare group -- ensemble {STAGED} m4 m2")["exit_code"] == 0
    assert not list(terminal.evidence.glob("call-*/submit-intent.json"))


def test_terminal_respects_custom_partitions_and_durable_delivery(tmp_path):
    from hashlib import sha256
    from time import monotonic
    from src.ambit.ensemble_controls import DIRECT, NAME, EnsembleTerminal

    for folder in ("project", "stage", "output", "journal"):
        (tmp_path / folder).mkdir()
    raw = b"weather"
    (tmp_path / "project" / NAME).write_bytes(raw)
    launched = []

    def launch(source, members, attempt, deadline):
        launched.append((source, members))
        return dict(state="completed", job_id=str(100 + len(launched)), science="intermediate",
                    worker_policy_verified=True, slurm_state="COMPLETED")

    terminal = EnsembleTerminal(tmp_path, "A", sha256(raw).hexdigest(), launch, monotonic() + 60)
    assert terminal.dispatch("bad-copy", "cp /project/missing /stage/missing")["exit_code"]
    assert not list((tmp_path / "stage").iterdir())
    for n, members in enumerate(("m1 m3 m4", "m2")):
        assert terminal.dispatch(f"prepare-{n}", f"ambit-prepare part{n} -- ensemble {DIRECT} {members}")["exit_code"] == 0
        submitted = terminal.dispatch(f"submit-{n}", f"sbatch part{n}")
        assert submitted["exit_code"] == 0
        assert terminal.dispatch(f"submit-{n}", f"sbatch part{n}") == submitted
    assert launched == [(DIRECT, ["m1", "m3", "m4"]), (DIRECT, ["m2"])]
    assert terminal.dispatch("too-early", "ambit-aggregate m1 m2 m3 m4")["exit_code"]


def test_partial_members_remain_available(tmp_path):
    import json
    from src.ambit.ensemble_science import MEMBERS
    from src.ambit.ensemble_site import keep_completed
    work = tmp_path / "work"
    work.mkdir()
    (tmp_path / "output").mkdir()
    result = dict(member="m1", parameters=MEMBERS["m1"], job="41", forcing_sha256="a", converted_sha256="b", series={})
    (work / "m1-result.json").write_text(json.dumps(result))
    verdict = keep_completed(tmp_path, work, ["m1", "m2"], "41", result)
    assert verdict == dict(scientific_result="fail", completed=["m1"])
    assert (tmp_path / "output/m1.json").exists() and not (tmp_path / "output/m2.json").exists()


def test_operation_projection_keeps_one_open_for_a_shared_process(tmp_path):
    import json
    from pathlib import Path
    from src.ambit.attributed_operations import encode, export, digest
    from src.ambit.attributed_analysis import analyze
    from src.ambit.ensemble_publication import observations
    members = [dict(member=m, verdict={"passed":True}, native_verified=True,
                    artifact_sha256=m, parameters_sha256=m, begin={}) for m in ("m1", "m2")]
    job = dict(job="1", call_id="call", scheduler=True, covered=True, steps=["1.0"],
               source="/shared-project/input", attempts=members,
               opens=[dict(record=7, source_sha256="pin", result=3, write=False, verified_backing=True)])
    case = dict(id="run/case", case="case", profile="A", jobs=[job], passed=True,
                login_complete=True, stage_bytes=0, science={"passed":True})
    payload = encode(observations({"cases":[case]}))
    (tmp_path / "observations.json").write_bytes(payload)
    selection = tmp_path / "selection.json"
    selection.write_bytes(encode(dict(schema="ambit.operation-selection/v1",
                          groups=[dict(adapter="portable/v1", source="observations.json", assignments=[case["id"]])],
                          sources={"observations.json":digest(payload)})))
    spec = Path(__file__).resolve().parents[2] / "docs/ambit/ensemble_measurements_v1.json"
    export(selection,tmp_path,tmp_path/"table",spec_path=spec)
    analyze(tmp_path/"table",spec,tmp_path/"analysis")
    results = json.loads((tmp_path/"analysis/analysis.json").read_bytes())["trials"][case["id"]]
    assert results["members"]["union"] == ["m1","m2"]
    assert results["forcing_opens"]["total"] == 1


def test_empty_stores_and_dry_forcing():
    assert run_gr4j([(0.0, 1.0)] * 5, (257.238, 1.012, 88.235, 2.208)) == [0.0] * 5


def test_measured_ensemble_coverage_uses_worker_and_result_evidence():
    from src.ambit.ensemble_publication import observations
    from src.ambit.study_history_mapping import ensemble_job

    job = dict(job="7", call_id="call", scheduler=False, accounting_verified=True, scheduler_state="FAILED",
               intended=["m1"], covered=True, steps=["7.0"], source="/shared-project/input", attempts=[], opens=[],
               result_receipt=dict(scientific_result="fail", completed=[]))
    case = dict(id="run/agent", case="agent", profile="D", state="closed", journal_closed=True,
                cost=dict(confirmed_job_ids=["7"], unresolved_submissions=0), login_complete=True,
                science=dict(passed=False), stage_bytes=0, jobs=[job])
    def coverage():
        return observations(dict(cases=[case]), live=True)["trials"][0]["coverage"]
    assert coverage()["forcing_opens"] == dict(expected=["7"], covered=["7"], reason=None)
    assert coverage()["members"]["covered"]
    assert ensemble_job("7", [], case, {"source":"qualification.json"})["science"] == "fail"
    job["result_receipt"] = dict(scientific_result="fail", completed=["m1"])
    assert not coverage()["members"]["covered"]
    del job["result_receipt"]
    assert not coverage()["members"]["covered"]
    assert ensemble_job("7", [], case, {"source":"qualification.json"})["science"] == "unknown"
    job["covered"] = False
    assert coverage()["forcing_opens"]["covered"] == []
    case.update(jobs=[], cost=dict(confirmed_job_ids=[], unresolved_submissions=0))
    assert coverage()["forcing_opens"] == dict(expected=[], covered=[], reason=None)
    case["cost"]["unresolved_submissions"] = 1
    assert coverage()["forcing_opens"]["reason"]
    case["cost"]["unresolved_submissions"] = 0
    case["journal_closed"] = False
    assert coverage()["forcing_opens"]["reason"]


def test_single_task_shim_exits_without_a_peer():
    import subprocess
    import sys
    from src.ambit.ensemble_site import SINGLE_TASK
    version = subprocess.check_output(["/bin/bash", "-c", 'printf "%s" "${BASH_VERSINFO[0]}"'], text=True)
    if int(version) < 4:
        pytest.skip("the White Lion launch shim targets the site's Bash 4+")
    process = subprocess.run(
        ["/bin/bash", "-c", SINGLE_TASK, "ambit-rank", sys.executable, "-B", "-c",
         'import os; print(os.environ["APPTAINERENV_SLURM_JOB_ID"])'],
        env={"SLURM_PROCID": "0", "SLURM_LOCALID": "0", "SLURM_JOB_ID": "41", "SLURM_STEP_ID": "0"},
        capture_output=True, text=True, timeout=3, check=True)
    assert process.stdout.strip() == "41"


@pytest.mark.parametrize("fault", ["missing member", "duplicate", "switched", "missing day", "cancel", "nan", "wrong mean"])
def test_exact_labelled_series_and_independently_checked_summary(fault):
    expected = {"m1": {"2020-01-01": 1.0}, "m2": {"2020-01-01": 3.0}}
    rows = [(name, values.copy()) for name, values in expected.items()]
    summary = {"2020-01-01": 2.0}
    if fault == "missing member":
        rows.pop()
    elif fault == "duplicate":
        rows.append(rows[0])
    elif fault == "switched":
        rows = [("m1", rows[1][1]), ("m2", rows[0][1])]
    elif fault == "missing day":
        rows[0][1].clear()
    elif fault == "cancel":
        rows[0][1]["2020-01-01"] += 0.5
        rows[1][1]["2020-01-01"] -= 0.5
    elif fault == "nan":
        rows[0][1]["2020-01-01"] = float("nan")
    elif fault == "wrong mean":
        summary["2020-01-01"] = 2.1
    assert not check(expected, rows, summary)["passed"]
    assert check(expected, list(expected.items()), {"2020-01-01": 2.0})["passed"]
