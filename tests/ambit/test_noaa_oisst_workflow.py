from datetime import date
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys

import pytest
import yaml

from src.ambit import noaa_oisst_workflow as workflow

np = pytest.importorskip("numpy")


def test_worker_routes_use_same_pinned_inputs_and_complete_result(tmp_path, monkeypatch):
    days = workflow.days_between(date(2023, 5, 1), date(2023, 5, 4))
    payloads = {day: day.isoformat().encode() for day in days}
    monkeypatch.setattr(workflow, "download", payloads.__getitem__)
    monkeypatch.setattr(workflow, "read_grid", lambda payload, day: _grid(int(payload[-2:])))
    frozen = tmp_path / "frozen"
    workflow.freeze(frozen, days)
    manifest = frozen / "manifest.json"
    reference = frozen / "reference.json"
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / workflow.input_name(days[0])).write_bytes(payloads[days[0]])
    assert workflow.stage(manifest, stage) == tuple(days[1:])

    for route in ("direct", "staged"):
        if route == "staged":
            monkeypatch.setattr(workflow, "download", lambda day: pytest.fail("staged worker used the archive"))
        output = tmp_path / route
        output.mkdir()
        for rank in range(2):
            workflow.worker(manifest, output, route, rank, 2, staged=stage if route == "staged" else None)
        result = workflow.validate(manifest, reference, output, route, 2)
        assert [item["date"] for item in result["days"]] == [day.isoformat() for day in days]
        assert [item["rank"] for item in result["days"]] == [0, 1, 0, 1]


def test_corrupt_input_and_missing_worker_fail(tmp_path, monkeypatch):
    days = workflow.days_between(date(2023, 5, 1), date(2023, 5, 2))
    monkeypatch.setattr(workflow, "download", lambda day: day.isoformat().encode())
    monkeypatch.setattr(workflow, "read_grid", lambda payload, day: _grid(1))
    frozen = tmp_path / "frozen"
    workflow.freeze(frozen, days)
    manifest = frozen / "manifest.json"
    stage = tmp_path / "stage"
    stage.mkdir()
    (stage / workflow.input_name(days[0])).write_bytes(b"wrong bytes")
    with pytest.raises(ValueError, match="SHA-256"):
        workflow.stage(manifest, stage)
    with pytest.raises(ValueError, match="SHA-256"):
        workflow.worker(manifest, tmp_path, "staged", 0, 2, staged=stage)
    with pytest.raises(ValueError, match="worker receipts"):
        workflow.validate(manifest, frozen / "reference.json", tmp_path, "direct", 2)


def test_area_weighted_mean_matches_independent_reference():
    latitudes, grid = _grid(10)
    count, mean = workflow.summarize(latitudes, grid)
    ref_count, ref_mean = workflow.reference_summary(latitudes, grid)
    assert count == ref_count == 3
    assert mean == pytest.approx(ref_mean, abs=1e-12)
    assert min(grid.compressed()) < mean < max(grid.compressed())


def test_validation_rejects_wrong_numbers_even_with_all_days(tmp_path, monkeypatch):
    days = (date(2023, 5, 1),)
    monkeypatch.setattr(workflow, "download", lambda day: b"sample")
    monkeypatch.setattr(workflow, "read_grid", lambda payload, day: _grid(1))
    frozen = tmp_path / "frozen"
    workflow.freeze(frozen, days)
    manifest = frozen / "manifest.json"
    monkeypatch.setattr(workflow, "summarize", lambda latitudes, grid: (3, 10.0))
    workflow.worker(manifest, tmp_path, "direct", 0, 1)
    with pytest.raises(ValueError, match="scientific result"):
        workflow.validate(manifest, frozen / "reference.json", tmp_path, "direct", 1)


def test_reads_noaa_layout_and_decodes_scale_and_fill_value(tmp_path):
    netcdf = pytest.importorskip("netCDF4")
    sample = tmp_path / "sample.nc"
    latitude = np.arange(30.125, 60, 0.25)
    longitude = np.arange(310.125, 335, 0.25)
    day = date(2023, 5, 1)
    with netcdf.Dataset(sample, "w") as dataset:
        for dimension, values in {"time": [0], "zlev": [0], "lat": latitude, "lon": longitude}.items():
            dataset.createDimension(dimension, len(values))
            coordinate = dataset.createVariable(dimension, "f8", (dimension,))
            coordinate[:] = values
        dataset.variables["time"].units = "days since 2023-05-01 12:00:00"
        anomaly = dataset.createVariable("anom", "i2", ("time", "zlev", "lat", "lon"), fill_value=-999)
        anomaly.units = "Celsius"
        anomaly.scale_factor = 0.01
        anomaly.set_auto_maskandscale(False)
        anomaly[:] = 250
        anomaly[0, 0, 0, 0] = -999
    lats, values = workflow.read_grid(sample.read_bytes(), day)
    assert lats.tolist() == latitude.tolist()
    assert values.count() == len(latitude) * len(longitude) - 1
    assert values[0, 1] == pytest.approx(2.5)


def test_white_lion_bootstrap_keeps_dependencies_in_the_shared_run():
    playbook = Path(__file__).resolve().parents[2] / "deploy/ansible/noaa_oisst_paired_feasibility_v01.yml"
    play = yaml.safe_load(playbook.read_text())[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assert "ambit_oisst_bootstrap" in play["vars"]["oisst_python"]
    assert "oisst_run + '/venv/bin/python'" in play["vars"]["oisst_python"]
    assert list(tasks).index("Prepare the private scientific Python environment") < list(tasks).index(
        "Check the selected workload interpreter"
    )
    setup = tasks["Prepare the private scientific Python environment"]["block"]
    install = setup[-1]["ansible.builtin.command"]["argv"]
    assert install[0] == "{{ oisst_python }}"
    assert "--require-hashes" in install
    assert "--only-binary=:all:" in install
    for route in ("direct-read", "staged-input"):
        command = tasks[f"Submit the {route} allocation"]["ansible.builtin.command"]["argv"]
        assert "{{ oisst_python }}" in command
        assert "--nodes=4" in command and "--ntasks=8" in command


def test_white_lion_writes_exact_input_bytes_as_the_run_account(tmp_path):
    root = Path(__file__).resolve().parents[2]
    play = yaml.safe_load((root / "deploy/ansible/noaa_oisst_paired_feasibility_v01.yml").read_text())[0]
    assert "ansible.builtin.copy" not in yaml.safe_dump(play)
    writer = next(task for task in play["tasks"] if task["name"] == "Write the private run inputs")
    command = writer["ansible.builtin.command"]
    assert command["stdin_add_newline"] is False
    payloads = {
        "workflow.py": (root / "src/ambit/noaa_oisst_workflow.py").read_bytes(),
        "requirements.txt": (root / "deploy/ansible/files/noaa_oisst_requirements_v01.txt").read_bytes(),
        "batch.sh": play["vars"]["oisst_batch_script"].encode(),
    }
    assert {item["name"] for item in writer["loop"]} == set(payloads)
    for item in writer["loop"]:
        path = tmp_path / item["name"]
        argv = [sys.executable, "-c", command["argv"][2], str(path), item["mode"]]
        subprocess.run(argv, input=payloads[item["name"]], check=True, capture_output=True)
        assert path.read_bytes() == payloads[item["name"]]
        assert stat.S_IMODE(path.stat().st_mode) == int(item["mode"], 8)
        result = subprocess.run(argv, input=b"replace", capture_output=True)
        assert result.returncode != 0
        assert path.read_bytes() == payloads[item["name"]]


def test_observed_pair_separates_preparation_and_prevents_repeat_submission():
    playbook = Path(__file__).resolve().parents[2] / "deploy/ansible/noaa_oisst_paired_feasibility_v01.yml"
    play = yaml.safe_load(playbook.read_text())[0]
    tasks = {task["name"]: task for task in play["tasks"]}
    assert tasks["Generate inputs and scientific reference before submission"]["tags"] == ["oisst_prepare"]
    assert tasks["Prepare the private scientific Python environment"]["tags"] == ["oisst_prepare"]
    once = tasks["Reserve the execution attempt once"]
    assert once["tags"] == ["oisst_execute"]
    argv = once["ansible.builtin.command"]["argv"]
    assert argv[-1] == "{{ oisst_run }}/execution-started"
    assert "-p" not in argv
    for route in ("direct-read", "staged-input"):
        task = f"Submit the {route} allocation"
        assert tasks[task]["tags"] == ["oisst_execute"]
        assert list(tasks).index(task) > list(tasks).index("Reserve the execution attempt once")


@pytest.mark.parametrize("fail", ["", "oisst_execute", "check"])
@pytest.mark.parametrize("mode", ["routes", "controllers", "upgrade", "policy-qualify"])
def test_observer_runner_closes_owned_capture_after_execution_or_precheck(tmp_path, fail, mode):
    repository = Path(__file__).resolve().parents[2]
    playbooks = tmp_path / "deploy/ansible"
    temp = tmp_path / "temp"
    playbooks.mkdir(parents=True)
    temp.mkdir()
    runner = playbooks / "run_noaa_oisst_observed_v01.sh"
    shutil.copy(repository / "deploy/ansible" / runner.name, runner)
    for host in ["login", "node4", "node5", "node6", "node7"]:
        for prefix in ["obs-stage-20261119-fast-001", "obs-stage-20261120-listener-001", "obs-live-20261120-split-ckpt-002",
                       "obs-live-oisst-20261120t205347z", "obs-live-oisst-listener-20261120t221634z"]:
            (temp / f"{prefix}-white-lion-{host}.json").write_text("{}")
    fake_wrapper = playbooks / "run_white_lion_ansible.sh"
    fake_wrapper.write_text('''#!/bin/bash
printf '%s %s\\n' "$AMBIT_ANSIBLE_LIMIT" "$*" >> "$TEST_CALLS"
if [[ -n "$TEST_FAIL" && " $* " == *" $TEST_FAIL "* ]]; then exit 7; fi
if [[ "$TEST_FAIL" == check && " $* " == *" ambit_oisst_observer_action=check "* ]]; then exit 7; fi
''')
    fake_wrapper.chmod(0o700)
    calls = tmp_path / "calls"
    label = {"controllers": "controller-test", "policy-qualify": "policy-qualify-test"}.get(mode, "test")
    stage = "obs-stage-20261120-listener-001" if mode == "upgrade" else "obs-stage-20261119-fast-001"
    finished = subprocess.run(["bash", str(runner), label], capture_output=True,
                              env={**os.environ, "TEST_CALLS": str(calls), "TEST_FAIL": fail,
                                   "AMBIT_OISST_MODE": "routes" if mode == "upgrade" else mode,
                                   "AMBIT_OISST_FILESYSTEM_SCOPE": "true" if mode == "policy-qualify" else "false",
                                   "AMBIT_OISST_OBSERVER_STAGE": stage,
                                   "AMBIT_OISST_PREVIOUS_STAGE": "obs-stage-20261119-fast-001"})
    assert finished.returncode == (7 if fail else 0), finished.stdout + finished.stderr
    lines = calls.read_text().splitlines()
    assert "--tags oisst_prepare" in lines[0]
    expected_playbook = ("noaa_oisst_controller_pilot" if mode in ("controllers", "policy-qualify")
                         else "noaa_oisst_paired_feasibility")
    assert expected_playbook in lines[0]
    assert lines[1].split()[0] == "white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7"
    assert "session_activate" in lines[1]
    assert f"observer_session_stage_id={stage}" in lines[1]
    assert "observer_session_previous_stage_id=obs-stage-20261119-fast-001" in lines[1]
    assert "ambit_oisst_observer_action=check" in lines[2]
    assert any("--tags oisst_execute" in line for line in lines) == (fail != "check")
    for line in (item for item in lines if "--tags oisst_execute" in item):
        assert (f"ambit_oisst_filesystem_stage={stage}" in line) == (mode == "policy-qualify")
    assert "ambit_oisst_observer_action=stop" in lines[-3]
    assert "retained_reports" in lines[-2]
    assert "session_audit" in lines[-1]


def _grid(value):
    return np.array([30.125, 59.875]), np.ma.array([[0.5, value], [1.0, 2.0]], mask=[[False, False], [True, False]])
