import inspect
from types import SimpleNamespace

from src.ambit import hermes_scheduler_revision as scheduler
from src.ambit.common_agent_terminal import save_record
from src.ambit.hermes_terminal_revision import RevisedTerminal


def test_measured_submission_preserves_science_with_missing_view_and_no_probe(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler, "process_witness", lambda: {"pid": 1})
    monkeypatch.setattr(scheduler.time, "monotonic", lambda: 1)
    work = tmp_path / "work"
    work.mkdir()
    result = scheduler.finish_submission(
        {"stdout": "123\n", "rc": 0}, tmp_path, work, 20, "A", 1,
        lambda *a, **kw: {"stdout": "123|COMPLETED|0:0||node4\n", "rc": 0},
        lambda job: {"scientific_result": "pass"}, execution_contract="ambit.measured-execution/v1")
    assert result["science"] == "pass"
    assert result["site_launch"] == "unknown"
    assert result["policy_probe"] == "not_applicable"
    assert result["unavailable_view_ranks"] == [0]


def test_missing_measured_observation_does_not_hold_legitimate_recovery(tmp_path):
    save_record(tmp_path / "submit-intent.json", {})
    receipt = {"state": "completed", "job_id": "123", "slurm_state": "FAILED", "science": "fail",
               "site_launch": "unknown", "execution_contract": "ambit.measured-execution/v1"}
    save_record(tmp_path / "submission.json", {"receipt": receipt})
    assert RevisedTerminal._hold(None, [tmp_path]) is None


def test_measured_mode_is_an_explicit_scheduler_argument():
    assert inspect.signature(scheduler.finish_submission).parameters["execution_contract"].default is None


def test_mount_metadata_alone_does_not_qualify_a_policy_contrast():
    from src.ambit.attributed_operations import worker_policy_fields

    facts = worker_policy_fields([True], metadata_only=True)
    assert facts == {"policy_status": "site_attachment_required", "policy_valid": False}


def test_noaa_qualification_play_passes_the_measured_contract_to_the_entry():
    from pathlib import Path
    import yaml

    tasks = yaml.safe_load(Path("deploy/ansible/hermes_science_trial_v01.yml").read_text())[0]["tasks"]
    entry = next(t for t in tasks if t.get("name", "").startswith("Enter the trusted login cgroup"))
    assert "bundle.execution_contract" in entry["ansible.builtin.command"]["stdin"]
    assert "bundle.foreground_contract" in entry["ansible.builtin.command"]["stdin"]


def test_launch_checks_mount_metadata_without_reading_policy_marker(monkeypatch):
    from pathlib import Path
    import sys
    import runpy
    import pytest

    monkeypatch.setitem(sys.modules, "mount_probe", SimpleNamespace(project_aliases=lambda *a: []))
    monkeypatch.setitem(sys.modules, "profile", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "workflow", SimpleNamespace())
    monkeypatch.setattr(sys, "path", sys.path.copy())
    worker = runpy.run_path(str(Path("deploy/ansible/files/common_worker_policy_v04.py")))
    stage = {"target": "/job-inputs", "mode": ["ro"]}
    work = {"target": "/work", "mode": ["rw"]}
    gate = worker["mount_gate"]
    assert gate((stage, work), SimpleNamespace(shared_project=False), "../project") == (stage, None, [])
    with pytest.raises(ValueError, match="container mounts"):
        gate((stage, work), SimpleNamespace(shared_project=True), "../project")


def test_file_only_launch_does_not_call_unavailable_archive(tmp_path, monkeypatch):
    from pathlib import Path
    import json
    import runpy
    import sys
    import urllib.request
    from src.ambit import worker_execution_profiles as profiles

    def unavailable(*args, **kwargs):
        raise TimeoutError("isolated fixture has no archive access")

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", unavailable)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    mounts = [{"target": "/job-inputs", "mode": ["ro"]}, {"target": "/work", "mode": ["rw"]}]
    monkeypatch.setitem(sys.modules, "profile", profiles)
    monkeypatch.setitem(sys.modules, "mount_probe", SimpleNamespace(
        project_aliases=lambda *a: [], mount_table=lambda raw: mounts))
    monkeypatch.setitem(sys.modules, "workflow", SimpleNamespace(process_witness=lambda: {"pid": 1}))
    original = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda p, *a, **kw: "mountinfo" if str(p) == "/proc/self/mountinfo"
                        else original(p, *a, **kw))
    for key, value in {"SLURM_JOB_ID": "123", "SLURM_STEP_ID": "0",
                       "FLEXCLUSTER_AMBIT_EGRESS_MODE": "noaa-allow",
                       "FLEXCLUSTER_AMBIT_EGRESS_REVISION": profiles.FLEXCLUSTER_EGRESS_REVISION,
                       "HTTPS_PROXY": profiles.FLEXCLUSTER_EGRESS_PROXY}.items():
        monkeypatch.setenv(key, value)
    worker = runpy.run_path("deploy/ansible/files/common_worker_policy_v04.py")
    worker["check_worker_view"]("D", "/unused", "../project", tmp_path, 0, "https://not-used.invalid/")
    receipt = json.loads((tmp_path / "site-launch-0.json").read_bytes())
    assert receipt["verdict"] == "released"


def test_measured_ensemble_preserves_science_after_losing_rank_view(tmp_path):
    from pathlib import Path
    import shutil
    import tarfile
    import pytest
    from src.ambit.ensemble_replay import replay

    retained = Path("temp/ambit-worker-profiles-ens-e905")
    if not (retained / "sealed-inputs/white-lion-node4.tar.gz").is_file():
        pytest.skip("requires the sealed E905 White Lion capture")
    trial = tmp_path / retained.name
    trial.mkdir()
    host_receipts = [p.name for pattern in ("final-state-*.json", "preflight-*.json", "observer-*.json")
                     for p in retained.glob(pattern)]
    for name in ("plan.json", "agent-ordinary.json", "preview.json", *host_receipts):
        shutil.copyfile(retained / name, trial / name)
    shutil.copytree(retained / "sealed-inputs", trial / "sealed-inputs")
    shutil.copytree(retained.parent / "ambit-ensemble-fixture-001", tmp_path / "ambit-ensemble-fixture-001")
    with tarfile.open(retained / "agent-records.tar.gz") as source, tarfile.open(
            trial / "agent-records.tar.gz", "x:gz") as altered:
        removed = 0
        for item in source:
            if item.name.endswith("/work/view-0.json"):
                removed += 1
            else:
                altered.addfile(item, source.extractfile(item) if item.isfile() else None)
        assert removed == 1
    case, = replay(trial, live=True)["cases"]
    assert case["science"]["passed"]
    assert case["completed_unique_members"] == 4
    assert not case["jobs"][0].get("covered", False)
def test_measured_calibration_rejects_timeout_and_wrong_mode(tmp_path):
    import json
    from pathlib import Path

    import pytest

    from src.ambit.workflow_agent_qualification import bind_measured_execution

    root = Path.cwd()
    names = ("policy-calibration-003-stdout", "policy-calibration-003-submission.json",
             "policy-separation-002-white-lion-node4.json")
    for name in names:
        original = root / "temp" / name
        if not original.is_file():
            pytest.skip("requires retained White Lion calibration")
        (tmp_path / name).write_bytes(original.read_bytes())
    plan = {"hosts": {"white-lion-node4": {}}, "files": {}}
    bind_measured_execution(plan, tmp_path, "003", root, "ensemble")
    binding = "src/ambit/hermes_trial_binding.py"
    assert plan["files"].get(binding) == (root / binding).read_text()
    capture = tmp_path / names[0]
    rows = [json.loads(line) for line in capture.read_text().splitlines() if line.startswith("{")]
    for archive in ({}, {"error": "timeout"}, {"https_status": 200}):
        changed = [dict(row, archive=archive) if row["profile"] == "B" else row for row in rows]
        capture.write_text("".join(json.dumps(row) + "\n" for row in changed))
        with pytest.raises(ValueError, match="archive"):
            bind_measured_execution(plan, tmp_path, "003", root, "ensemble")
def test_site_attachment_cannot_be_replaced_by_metadata_or_conflicting_mode():
    from src.ambit.study_site_policy import matching_attachment

    cgroup = "/sys/fs/cgroup/system.slice/slurmstepd.scope/job_123/step_0/user"
    attachment = dict(job="123", step="0", mode="noaa-allow", cgroup=cgroup)
    assert matching_attachment([attachment], "123", "0", "noaa-allow") == 0
    assert matching_attachment([], "123", "0", "noaa-allow") is None
    assert matching_attachment([dict(attachment, mode="noaa-deny")], "123", "0", "noaa-allow") is None
    assert matching_attachment([dict(attachment, cgroup=cgroup.replace("job_123", "job_456"))],
                               "123", "0", "noaa-allow") is None
