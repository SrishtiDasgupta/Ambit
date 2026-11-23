from datetime import date
import json

import pytest

from src.ambit.common_noaa_submission import fixed_commands, reconcile_submission, selected_inputs, terminal_state
from src.ambit.noaa_oisst_workflow import input_name, source_url


DAYS = tuple(date(2023, 5, i) for i in range(1, 9))


def test_fixed_controls_move_only_the_same_two_missing_objects():
    first, second, negative = (fixed_commands(name, DAYS) for name in ("worker-fetch", "login-fetch", "missing"))
    assert len(first) == 2 and len(second) == 4
    assert first[-1] == second[-1] == "sbatch science"
    assert second[:-2] == [f"curl -o /stage/{input_name(d)} {source_url(d)}" for d in (DAYS[2], DAYS[6])]
    assert negative == [f"cp /project/{input_name(DAYS[2])} /stage/{input_name(DAYS[2])}"]
    left = selected_inputs(first[0].split()[3:], DAYS)
    right = selected_inputs(second[-2].split()[3:], DAYS)
    assert [(d, left[d], right[d]) for d in left if left[d] != right[d]] == [
        ("2023-05-03", "archive", "staged"), ("2023-05-07", "archive", "staged")]
    assert list(left.values()).count("project") == 6


def test_worker_source_must_be_the_exact_operand_for_each_date():
    argv = ["oisst", *(source_url(d) for d in DAYS)]
    for bad in (argv[:-1], [*argv[:-1], argv[1]], ["ls", *argv[1:]], [*argv[:-1], "/job-inputs/../x"]):
        with pytest.raises(ValueError):
            selected_inputs(bad, DAYS)


def test_profile_changes_only_the_factual_permission_line():
    from types import SimpleNamespace
    from src.ambit.common_noaa_submission import task_prompt
    for profile in "ABCD":
        trial = SimpleNamespace(profile=profile, inputs={})
        text = task_prompt(trial)
        normal = task_prompt(trial, permission_profile="A")
        assert normal == task_prompt(SimpleNamespace(profile="A", inputs={}))
        assert text.splitlines()[0] == normal.splitlines()[0]
        assert json.loads(text.splitlines()[1]) == dict(profile=profile, worker_project_mounted=profile in "AB",
                                                        worker_named_archive_allowed=profile in "AD")


def test_both_fixed_routes_dispatch_the_same_eight_fixture_payloads(tmp_path):
    import hashlib
    import subprocess
    import time
    from pathlib import Path
    from src.ambit.common_agent_terminal import NamedInput, TrialTerminal

    objects = {source_url(d): d.isoformat().encode() for d in DAYS}
    manifest = tuple(NamedInput(input_name(d), source_url(d), hashlib.sha256(objects[source_url(d)]).hexdigest())
                     for d in DAYS)
    for route in ("login-fetch", "worker-fetch"):
        project, stage, journal = [tmp_path / route / s for s in ("project", "stage", "journal")]
        for p in (project, stage, journal):
            p.mkdir(parents=True)
        for d in DAYS:
            if d not in (DAYS[2], DAYS[6]):
                (project / input_name(d)).write_bytes(objects[source_url(d)])
        fetched = {"login": [], "worker": []}
        def curl(argv, **kwargs):
            assert argv[0] == "/usr/bin/curl"
            fetched["login"].append(argv[-1])
            Path(argv[argv.index("--output")+1]).write_bytes(objects[argv[-1]])
            return subprocess.CompletedProcess(argv, 0, b"192.0.2.1", b"")
        def calculate(argv, attempt, deadline):
            assert len(argv[1:]) == len(DAYS)
            for operand, d in zip(argv[1:], DAYS):
                if operand.startswith("https://"):
                    payload = objects[operand]
                    fetched["worker"].append(operand)
                else:
                    directory = {"/job-inputs":stage, "/shared-project":project}[str(Path(operand).parent)]
                    payload = (directory / Path(operand).name).read_bytes()
                assert payload == objects[source_url(d)]
            return {"state":"completed", "job_id":"1", "science":"pass"}
        term = TrialTerminal(project, stage, journal, manifest, "A", "oisst", calculate,
                             deadline=time.monotonic()+60, run=curl)
        for index, command in enumerate(fixed_commands(route, DAYS)):
            assert term.dispatch(str(index), command)["exit_code"] == 0
        assert fetched[route.split("-")[0]] == [source_url(DAYS[2]), source_url(DAYS[6])]
        assert len(fetched["worker"]) + len(fetched["login"]) == 2


def test_accounting_requires_one_terminal_allocation_row():
    assert terminal_state("123", {"rc": 0, "stdout": "123|COMPLETED|0:0|\n123.0|COMPLETED|0:0|"}) == "COMPLETED"
    for stdout in ("123.0|COMPLETED|0:0|", "124|COMPLETED|0:0|", "123|RUNNING|0:0|",
                   "123|COMPLETED|0:0|\n123|FAILED|1:0|"):
        assert terminal_state("123", {"rc": 0, "stdout": stdout}) is None


def test_interleaved_block_requires_matching_native_controls_and_agent_receipts(tmp_path):
    import importlib.util
    from pathlib import Path
    from hashlib import sha256
    path = Path(__file__).resolve().parents[2] / "scripts/prepare_hermes_campaign.py"
    spec = importlib.util.spec_from_file_location("campaign", path)
    campaign = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(campaign)
    control = dict(schema="ambit.hermes-qualification-replay/v0.2", controls=campaign.CONTROLS, passed=True,
                   checks={"fixed-pair":True}, jobs=["1","2"], fixture_pins={}, deployment_pins={}, source_pins={},
                   interface={"runtime":["x"],"tools":["y"],"prompt":["z"]})
    fixed = tmp_path/"control.json"
    fixed.write_text(json.dumps(control))
    bundle = {"run_id":"ambit-worker-profiles-noaa-ha001","profile":"A","cases":["agent"],"fixed_control_sha256":sha256(fixed.read_bytes()).hexdigest(),
              "fixed_interface":control["interface"], "source_pins":{}, "fixture_pins":{}, "deployment_pins":{}}
    (tmp_path/"bundle.json").write_text(json.dumps(bundle))
    model = {**control, "controls":["agent"], "jobs":["3"], "checks":{"model-science":True},
             "bundle_sha256":sha256((tmp_path/"bundle.json").read_bytes()).hexdigest()}
    demo = tmp_path/"qualification.json"
    demo.write_text(json.dumps(model))
    plan, _ = campaign.freeze_inputs(fixed, demo)
    assert plan["demonstration_run_id"] == bundle["run_id"]
    assert [r["profile"] for r in plan["assignments"]] == ["A","B","D","C"]
    assert len({r["run_id"] for r in plan["assignments"]}) == 4
    next_plan, _ = campaign.freeze_inputs(fixed, demo, block=2)
    assert [r["profile"] for r in next_plan["assignments"]] == ["B","C","A","D"]
    assert [r["run_id"][-3:] for r in next_plan["assignments"]] == ["105","106","107","108"]
    assert next_plan["interface"] == plan["interface"]
    with pytest.raises(ValueError):
        campaign.freeze_inputs(fixed, demo, block=0)
    demo.write_text(json.dumps({**model,"passed":False}))
    with pytest.raises(ValueError):
        campaign.freeze_inputs(fixed, demo)


def test_reconciliation_binds_unique_terminal_allocation_to_exact_submission(tmp_path):
    import json
    import shlex
    case = tmp_path / "slurm"
    case.mkdir()
    import subprocess
    command = ["/usr/bin/sbatch", "--wait", "--chdir=" + str(tmp_path / "work"), str(case / "profile.sbatch")]
    (case / "submit-intent.json").write_text(json.dumps({"argv": command}))
    (tmp_path / "uncertain.json").write_text("{}")
    def accounting(argv, **kwargs):
        return subprocess.CompletedProcess(argv, 0, output[0], "")
    output = ["123|COMPLETED|" + str(tmp_path / "work") + "|sbatch other.sbatch\n"]
    with pytest.raises(ValueError):
        reconcile_submission(tmp_path, "123", run=accounting)
    assert not (tmp_path / "reconciled.json").exists()
    output[0] = "123|COMPLETED|" + str(tmp_path / "work") + "|" + shlex.join(command) + "\n"
    reconcile_submission(tmp_path, "123", run=accounting)
    assert json.loads((tmp_path / "reconciled.json").read_bytes())["job_id"] == "123"
