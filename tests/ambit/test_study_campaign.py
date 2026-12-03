from pathlib import Path

import pytest


def test_rank_evidence_option_requires_lammps_and_unmasked_sources(tmp_path):
    from src.ambit.study_campaign import rebuild

    campaign = dict(schema="ambit.study-campaign/v1", sealed={}, workflows={"heat": dict(workflow="heat")})
    out = tmp_path / "rebuild"
    for name in ["absent", "heat"]:
        with pytest.raises(ValueError, match="LAMMPS"):
            rebuild(campaign, b"{}", tmp_path, out, trajectory_rank_evidence=name)
    campaign["workflows"]["science"] = dict(workflow="lammps-lj-pair-histogram/v1")
    with pytest.raises(ValueError, match="withheld"):
        rebuild(campaign, b"{}", tmp_path, out, trajectory_rank_evidence="science", source_masks={"process"})
    assert not out.exists()


def test_rebuild_cli_exports_only_the_selected_study(tmp_path, monkeypatch):
    import json
    import sys
    from src.ambit.attributed_operations import digest, encode
    from src.ambit.study_campaign import main

    spec = tmp_path / "spec.json"
    spec.write_bytes(Path("docs/ambit/trajectory_measurements_v1.json").read_bytes())
    study = dict(schema="ambit.study-population/v1", workflow="lammps-lj-pair-histogram/v1",
                 campaign="control", kind="qualification", interface="test", starting_state="qualified",
                 specification=dict(path=spec.name, sha256=digest(spec.read_bytes())),
                 blocks=[dict(id="01", slots=[dict(id=f"{p}/agent", profile=p) for p in "ABCD"])])
    manifest = tmp_path / "campaign.json"
    manifest.write_bytes(encode(dict(schema="ambit.study-campaign/v1", sealed={spec.name: digest(spec.read_bytes())},
                                     workflows={"selected-study": study, "another-study": study})))
    out = tmp_path / "result"
    monkeypatch.setattr(sys, "argv", ["study_campaign", "rebuild", str(manifest), digest(manifest.read_bytes()),
                                      "--evidence", str(tmp_path), "--output", str(out),
                                      "--trajectory-rank-evidence", "selected-study"])
    main()
    selected = out / "workflows/selected-study/rank-evidence"
    assert len(json.loads((selected / "rank-network/summary.json").read_bytes())["trials"]) == 4
    assert (selected / "pathnames.json").is_file()
    assert not (out / "workflows/another-study/rank-evidence").exists()


def test_trajectory_independent_reader_keeps_acceptance_without_accounting(tmp_path, monkeypatch):
    from src.ambit import trajectory_publication as producer

    (tmp_path / "agent-records.tar.gz").touch()
    monkeypatch.setattr(producer, "_ordinary", lambda *args, **kwargs: ({}, {
        "call-one/slurm/accepted.json": b'{"job_id":"1"}',
        "call-two/slurm/accepted.json": b'{"job_id":"2"}',
        "call-two/slurm/accounting.json": b'{"rc":0,"stdout":"2.0|COMPLETED"}',
    }))
    monkeypatch.setattr(producer, "read", lambda path: {})
    monkeypatch.setattr(producer, "closed_host", lambda *args: (None, [], None, None, None))
    result = producer.independent(tmp_path, [{"case": "agent", "jobs": []}])["agent"]
    assert result["jobs"] == ["1", "2"]
    assert result["steps"] == ["2.0"] and result["unknown_accounting"] == ["1"]


def test_paper_binding_rejects_changed_prompt_and_separates_contract_fields():
    from src.ambit.study_release import assignment_binding, validate_binding
    from src.ambit.hermes_foreground_contract import VERSION
    from src.ambit.noaa_oisst_controller import MODEL
    from src.ambit.hermes_scheduler_revision import MEASURED_EXECUTION

    run = "ambit-worker-profiles-heat-sh201"
    plan = {"run_id": run, "purpose": "agent-qualification", "launch_path": "paper-agent/v1",
            "execution_contract": MEASURED_EXECUTION,
            "foreground_contract": {"version": VERSION, "tools_sha256": "e" * 64},
            "adapter_revision": "heat/v1", "model": MODEL, "assignments": [],
            "agent_assignment": {"id": run + "/agent", "profile": "A", "prompt": "public",
                                 "inventory": {}},
            "hosts": {"white-lion-login": {}, "white-lion-node4": {}},
            "qualification_predecessors": {"white-lion-login": "obs-live-login",
                                           "white-lion-node4": "obs-live-node4"},
            "stage": "obs-stage-test",
            "files": {"src/ambit/hermes_trial_binding.py": "binding"}}
    slot = {"id": run + "/agent", "profile": "A"}
    slot["binding"] = assignment_binding(plan, False)
    validate_binding(plan, slot, "heat", slot["binding"]["hook_sha256"])
    plan["agent_assignment"]["prompt"] = "modified"
    with pytest.raises(ValueError, match="assignment"):
        validate_binding(plan, slot, "heat", slot["binding"]["hook_sha256"])


def test_public_preview_and_stale_or_wrong_pin_do_not_invoke_dispatch(monkeypatch, tmp_path):
    import json

    from src.ambit import study_campaign

    root = Path.cwd() / "temp"
    frozen = root / "isc-paper-release-001.json"
    if not frozen.is_file():
        pytest.skip("requires the frozen paper release population")
    campaign = json.loads(frozen.read_bytes())
    slot = campaign["workflows"]["noaa"]["blocks"][0]["slots"][0]
    run = slot["id"].partition("/")[0]
    (tmp_path / run).mkdir()
    (tmp_path / run / "bundle.json").write_bytes((root / run / "bundle.json").read_bytes())
    monkeypatch.setattr(study_campaign.subprocess, "run",
                        lambda *args, **kwargs: pytest.fail("unexpected launch"))
    result = study_campaign.paper_assignment(tmp_path, campaign, "noaa", slot["id"], preview=True)
    assert result["profile"] == "B" and result["agent_cases"] == ["agent"] and result["fixed_cases"] == []
    assert result["provider_calls"] == result["slurm_submissions"] == 0
    (tmp_path / run / "launch-intent.json").touch()
    with pytest.raises(ValueError, match="attempted"):
        study_campaign.paper_assignment(tmp_path, campaign, "noaa", slot["id"], preview=False)
    slot["plan_sha256"] = "a" * 64
    with pytest.raises(ValueError, match="digest"):
        study_campaign.paper_assignment(tmp_path, campaign, "noaa", slot["id"], preview=False)


def test_lammps_particle_validator_admits_an_agent_only_paper_package():
    import json

    from src.ambit.trajectory_controls import validate_plan

    path = Path("temp/ambit-worker-profiles-traj-t910/plan.json")
    if not path.is_file():
        pytest.skip("requires a frozen trajectory release diagnostic")
    plan = json.loads(path.read_bytes())
    assert plan["assignments"] == []
    validate_plan(plan, plan["checker_sha256"])
    plan["assignments"].append({})
    with pytest.raises(ValueError, match="agent"):
        validate_plan(plan, plan["checker_sha256"])


def test_gr4j_launch_preview_requires_the_same_receipt_as_site():
    import json

    from src.ambit.study_campaign import paper_assignment

    root = (Path.cwd() / "temp").resolve()
    manifest = root / "isc-paper-release-diagnostic-001.json"
    if not manifest.is_file():
        pytest.skip("requires the original ensemble release diagnostic")
    campaign = json.loads(manifest.read_bytes())
    with pytest.raises(ValueError, match="ensemble preview"):
        paper_assignment(root, campaign, "ensemble", "ambit-worker-profiles-ens-e910/agent", preview=True)


@pytest.mark.parametrize("label", ("ensemble", "heat"))
def test_live_replay_accepts_frozen_agent_only_packages(label):
    from src.ambit.ensemble_replay import replay
    from src.ambit.seeded_heat_replay import recount

    suffix, reader = {"ensemble": ("ens-e911", replay), "heat": ("heat-sh910", recount)}[label]
    root = Path("temp") / ("ambit-worker-profiles-" + suffix)
    if not (root / "sealed-inputs/white-lion-login.json").is_file():
        pytest.skip("requires the sealed live release diagnostic")
    result = reader(root, live=True)
    row, = result["cases"]
    assert row["case"] == "agent" and row["science"]["passed"] is True


@pytest.mark.parametrize("suffix", ("noaa-ra910", "heat-sh910", "traj-t910", "ens-e910"))
def test_retry_regression_uses_the_actual_prepared_package(suffix, tmp_path):
    import json

    from tests.ambit.test_hermes_trial_binding import DispatchSpy, request, response

    file = Path("temp") / ("ambit-worker-profiles-" + suffix) / ("bundle.json" if suffix.startswith("noaa") else "plan.json")
    if not file.is_file():
        pytest.skip("requires a frozen release diagnostic package")
    plan = json.loads(file.read_bytes())
    source = plan["files"]["src/ambit/hermes_trial_binding.py"]
    namespace = {"__package__": "src.ambit"}
    exec(compile(source, str(file), "exec"), namespace)
    spy = DispatchSpy(tmp_path)
    binding = namespace["HermesBinding"](spy)
    binding.before_request("logical", request())
    binding.before_request("logical", request())
    binding.after_response("logical", response())
    assert binding.execute("ls /project", timeout=30)["returncode"] == 0
    assert binding.execute("ls /project", timeout=30)["returncode"] != 0
    assert len(spy.calls) == 1
    assert len(list(tmp_path.glob("provider-*/request.json"))) == 2


def test_collection_rejects_paper_and_unlisted_slots():
    from src.ambit.study_campaign import qualification_command

    slot = {"id": "ambit-worker-profiles-heat-sh904/agent", "profile": "A",
            "plan_sha256": "a" * 64}
    study = {"schema": "ambit.study-population/v1", "kind": "qualification", "workflow": "heat",
             "campaign": "fixture", "interface": "test/v1",
             "blocks": [{"id": "one", "slots": [slot, *[{"id": p, "profile": p} for p in "BCD"]]}]}
    assert qualification_command(study, slot["id"])[-3:] == ["heat", slot["id"].split("/")[0], "a" * 64]
    with pytest.raises(ValueError, match="held"):
        qualification_command(dict(study, kind="paper"), slot["id"])
    with pytest.raises(ValueError, match="not assigned"):
        qualification_command(study, "other/agent")


def test_sealed_stage_refuses_a_replaced_or_escaping_record(tmp_path: Path):
    from src.ambit.attributed_operations import digest
    from src.ambit.study_campaign import stage_record

    source = tmp_path / "old"
    source.mkdir()
    (source / "receipt").write_bytes(b"sealed")
    output = tmp_path / "new"
    output.mkdir()
    with pytest.raises(ValueError, match="digest"):
        stage_record(source, output, "receipt", digest(b"changed"))
    with pytest.raises(ValueError, match="escapes"):
        stage_record(source, output, "../new/receipt", digest(b"sealed"))
    stage_record(source, output, "receipt", digest(b"sealed"))
    assert (output / "receipt").read_bytes() == b"sealed"


def test_common_collection_routes_off_paper_noaa_and_refuses_paper_ids():
    from src.ambit.study_campaign import qualification_command

    slot = {"id": "ambit-worker-profiles-noaa-ra902/agent", "profile": "A", "plan_sha256": "b" * 64,
            "previous_stage": "obs-stage-test", "previous_session": "obs-live-test"}
    study = {"schema": "ambit.study-population/v1", "kind": "qualification", "workflow": "NOAA",
             "campaign": "fixture", "interface": "test/v1",
             "blocks": [{"id": "one", "slots": [slot, *[{"id": p, "profile": p} for p in "BCD"]]}]}
    assert qualification_command(study, slot["id"])[-3:] == [slot["id"].split("/")[0], "obs-stage-test", "obs-live-test"]
    slot["id"] = "ambit-worker-profiles-noaa-rm009/agent"
    with pytest.raises(ValueError, match="off-paper"):
        qualification_command(study, slot["id"])


def test_raw_rebuild_retains_unstarted_zero_recovery_and_source_loss():
    import json

    root = Path("temp/isc-readiness-rebuilt-101/workflows")
    if not root.is_dir():
        pytest.skip("requires the four-workflow sealed rebuild")
    def read(workflow, name):
        return json.loads((root / workflow / name).read_bytes())
    noaa = read("noaa", "table/manifest.json")["trials"]
    assert len(noaa) == 4
    assert noaa["ambit-worker-profiles-noaa-rm005/agent"]["state"] == "unstarted"
    assert noaa["ambit-worker-profiles-noaa-rm007/agent"]["job_verdicts"] == {"14913": "fail", "14914": "pass"}
    damaged = read("noaa", "analysis/analysis.json")["trials"]["ambit-worker-profiles-noaa-rm008/agent"]
    assert damaged["science_sockets"]["subtotal"] == 8 and damaged["science_sockets"]["total"] is None
    key = "ambit-worker-profiles-ens-e903/agent"
    zero = read("ensemble-zero", "table/manifest.json")["trials"][key]
    assert (zero["state"], zero["science"]) == ("closed", "no_submission")
    assert read("ensemble-zero", "analysis/analysis.json")["trials"][key]["jobs"]["total"] == 0
