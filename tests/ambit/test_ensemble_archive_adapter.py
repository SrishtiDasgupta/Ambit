from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import time
from urllib.error import URLError
import base64

import pytest

from src.ambit import ensemble_science
from src.ambit.ensemble_controls import DIRECT, STAGED, NAME, EnsembleTerminal, prompt_for
from src.ambit.ensemble_site import initialize


def test_legacy_measured_interface_retains_the_original_two_operands(tmp_path):
    root = tmp_path / "legacy"
    initialize(root, b"station")
    term = EnsembleTerminal(root, "A", sha256(b"station").hexdigest(), None,
                            time.monotonic() + 60, checked_prepare=True, site_owns_access=True)
    assert term.inventory["objects"][0]["archive"] is None
    assert term.dispatch("archive", f"ambit-prepare g -- ensemble {ensemble_science.OBJECT} m1")["exit_code"] == 1
    assert not (term.evidence / "invocation-g.json").exists()


@pytest.mark.parametrize("profile", "ABCD")
def test_three_worker_choices_and_explicit_login_transfers(tmp_path, profile):
    from src.ambit.ensemble_science import OBJECT
    raw = b"station"
    initialize(tmp_path / "trial", raw)
    launched = []

    def submit(source, members, attempt, end):
        launched.append((source, members))
        return dict(state="completed", job_id=str(100 + len(launched)), science="intermediate",
                    worker_policy_verified=True, slurm_state="COMPLETED")

    term = EnsembleTerminal(tmp_path / "trial", profile, sha256(raw).hexdigest(), submit,
                            time.monotonic() + 60, checked_prepare=True, site_owns_access=True,
                            archive_input=True)
    assert term.inventory["objects"] == [dict(name=NAME, archive=OBJECT, sha256=sha256(raw).hexdigest())]
    assert OBJECT in prompt_for(term) and "curl -o /stage/FILE URL" in prompt_for(term)
    assert term.dispatch("bad", f"ambit-prepare bad -- ensemble {OBJECT}.other m1")["exit_code"]
    assert not (term.evidence / "invocation-bad.json").exists()
    for i, source in enumerate((DIRECT, STAGED, OBJECT)):
        assert term.dispatch(f"prepare{i}", f"ambit-prepare g{i} -- ensemble {source} m4 m2")["exit_code"] == 0
        assert term.dispatch(f"submit{i}", f"sbatch g{i}")["exit_code"] == 0
    assert launched == [(source, ["m4", "m2"]) for source in (DIRECT, STAGED, OBJECT)]
    assert not (term.stage / NAME).exists()

    def fake_curl(argv, **kwargs):
        assert argv[0] == "/usr/bin/curl" and argv[-1] == OBJECT
        Path(argv[argv.index("--output") + 1]).write_bytes(raw)
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    term.run = fake_curl
    assert term.dispatch("fetch", f"curl -o /stage/{NAME} {OBJECT}")["exit_code"] == 0
    assert (term.stage / NAME).read_bytes() == raw


def load_worker(monkeypatch):
    import runpy
    monkeypatch.setitem(sys.modules, "ensemble_science", ensemble_science)
    monkeypatch.setitem(sys.modules, "workflow", SimpleNamespace(process_witness=lambda: {"pid": 42}))
    monkeypatch.setitem(sys.modules, "worker_policy", SimpleNamespace(
        publish=lambda path, value: path.write_text(json.dumps(value))))
    for key in ("SLURM_JOB_ID", "SLURM_STEP_ID", "SLURM_PROCID"):
        monkeypatch.setenv(key, "0")
    return runpy.run_path("deploy/ansible/files/ensemble_model.py")


@pytest.mark.parametrize("case", ("success", "denied", "changed", "redirected", "timeout", "origin_403"))
def test_worker_binds_actual_content_or_preserves_failed_request(tmp_path, monkeypatch, case):
    from unittest.mock import Mock
    from src.ambit.ensemble_science import OBJECT
    worker = load_worker(monkeypatch)
    source = b"weather"
    config = dict(archive_url=OBJECT, forcing_sha256=sha256(source).hexdigest())
    response = BytesIO(b"wrong" if case == "changed" else source)
    response.status = 200
    response.url = OBJECT + "/other" if case == "redirected" else OBJECT
    from urllib.error import HTTPError
    errors = {"denied": URLError(OSError("Tunnel connection failed: 403 Forbidden")),
              "origin_403": HTTPError(OBJECT, 403, "Forbidden", {}, None),
              "timeout": TimeoutError("read timed out")}
    opening = Mock(side_effect=errors.get(case), return_value=response)
    if case == "success":
        assert worker["read_input"](OBJECT, config, tmp_path, opening) == source
    else:
        with pytest.raises((ValueError, OSError)):
            worker["read_input"](OBJECT, config, tmp_path, opening)
    opening.assert_called_once_with(OBJECT, timeout=30)
    receipt = json.loads((tmp_path / "forcing-access.json").read_text())
    assert receipt["source"] == OBJECT
    assert receipt["outcome"] == ("verified" if case == "success" else "failed")
    if case == "changed":
        assert receipt["sha256"] == sha256(b"wrong").hexdigest()
    if case == "denied":
        assert receipt["proxy_connect_status"] == 403 and "sha256" not in receipt
    else:
        assert "proxy_connect_status" not in receipt


@pytest.mark.parametrize("difference", ["none", "wrong profile", "timeout", "wrong job", "succeeded", "missing access"])
def test_fixed_denial_requires_a_correlated_refused_proxy_tunnel(difference):
    from src.ambit.ensemble_controls import fixed_archive_refusal
    from src.ambit.ensemble_science import OBJECT
    from src.ambit.worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY, FLEXCLUSTER_EGRESS_REVISION
    job = dict(job_id="97", state="completed", slurm_state="FAILED", site_launch="released",
               science="fail", verdict=dict(scientific_result="fail", completed=[]))
    access = dict(source=OBJECT, job="97", step="0", rank=0, proxy_connect_status=403, outcome="failed",
                  proxy=FLEXCLUSTER_EGRESS_PROXY)
    gate = dict(job_id="97", step_id="0", rank=0, profile="C", mode="noaa-deny", verdict="released",
                revision=FLEXCLUSTER_EGRESS_REVISION)
    if difference == "wrong profile":
        gate["profile"] = "D"
    if difference == "timeout":
        access.pop("proxy_connect_status")
    if difference == "wrong job":
        access["job"] = "98"
    if difference == "succeeded":
        job["slurm_state"] = "COMPLETED"
    if difference == "missing access":
        access = {}
    assert fixed_archive_refusal("C", job, gate, access) is (difference == "none")


@pytest.mark.parametrize("difference", ["none", "wrong bytes", "different process", "wrong response", "missing member"])
def test_positive_archive_control_requires_requested_object_and_group(difference):
    from src.ambit.ensemble_replay import verified_input_result
    from src.ambit.worker_execution_profiles import FLEXCLUSTER_EGRESS_PROXY
    url = ensemble_science.OBJECT
    proc = dict(pid=77, host="worker", boot_id="boot", start_ticks=99, observed_boottime_ns=100)
    begin = dict(begin=proc, proxy=FLEXCLUSTER_EGRESS_PROXY, job="97", step="0", rank=0, source=url)
    result = dict(begin, end=dict(proc, observed_boottime_ns=110), outcome="verified", sha256="abc",
                  bytes=4, response_url=url, http_status=200)
    attempt = dict(member="m3", begin=dict(process=dict(proc, observed_boottime_ns=111)),
                   identity=True, verdict=dict(passed=True))
    job = dict(job="97", source=url, application_input_begin=begin, application_input_result=result,
               intended=["m3"], attempts=[attempt])
    if difference == "wrong bytes":
        result["bytes"] = 5
    if difference == "different process":
        attempt["begin"]["process"]["start_ticks"] += 1
    if difference == "wrong response":
        result["response_url"] += "?m=1"
    if difference == "missing member":
        job["attempts"] = []
    assert verified_input_result(job, dict(forcing_sha256="abc", forcing_bytes=4)) is (difference == "none")


def test_publication_rejects_an_unbound_archive_plan(tmp_path):
    from src.ambit.ensemble_controls import ARCHIVE_ADAPTER
    from src.ambit.ensemble_publication import publish
    (tmp_path / "plan.json").write_text(json.dumps({"adapter_revision": ARCHIVE_ADAPTER}))
    with pytest.raises(ValueError, match="ensemble workflow, checker or reference"):
        publish(tmp_path, tmp_path / "published", live=True)
    assert not (tmp_path / "published").exists()


def test_snapshot_preview_validates_science_and_packages_the_same_input(tmp_path):
    from src.ambit.ensemble_controls import ARCHIVE_ADAPTER
    from src.ambit.workflow_agent_preview import freeze, CONTROL

    raw = b"".join(
        (f"{ensemble_science.STATION}{year}{month:02d}{var}" + "   10   " * 31 + "\n").encode()
        for year in (2019, 2020) for month in range(1, 13) for var in ("PRCP", "TMIN", "TMAX"))
    converted = sha256(json.dumps(ensemble_science.forcing(raw), separators=(",", ":")).encode()).hexdigest()
    previous = raw + raw.splitlines(keepends=True)[0].replace(b"2019", b"2025")
    snapshot = tmp_path / "snapshot"
    snapshot.write_bytes(raw)
    pin = sha256(raw).hexdigest()
    schema, _, name = CONTROL["ensemble"]
    package = tmp_path / name
    package.mkdir()
    assignments = []
    for profile in "ABCD":
        root = tmp_path / profile
        initialize(root, previous)
        terminal = EnsembleTerminal(root, profile, sha256(previous).hexdigest(), None, time.monotonic() + 60)
        assignments.append(dict(profile=profile, prompt=prompt_for(terminal), inventory=terminal.inventory))
    plan = dict(run_id=name, schema=schema, deadline_seconds=1800, assignments=assignments, files={},
                hosts={}, stage="stage", python="python", interface={}, converted_sha256=converted,
                forcing=base64.b64encode(previous).decode(), forcing_sha256=sha256(previous).hexdigest())
    (package / "plan.json").write_text(json.dumps(plan))
    preview = tmp_path / "preview.json"
    with pytest.raises(ValueError, match="snapshot"):
        freeze("ensemble", tmp_path, preview, archive_snapshot=snapshot, archive_sha256="0"*64)
    plan["converted_sha256"] = "0"*64
    (package / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="scientific input"):
        freeze("ensemble", tmp_path, preview, archive_snapshot=snapshot, archive_sha256=pin)
    plan["converted_sha256"] = converted
    (package / "plan.json").write_text(json.dumps(plan))
    freeze("ensemble", tmp_path, preview, archive_snapshot=snapshot, archive_sha256=pin)
    data = json.loads(preview.read_text())
    assert data["adapter_revision"] == ARCHIVE_ADAPTER and data["input"]["sha256"] == pin
    assert base64.b64decode(data["input"]["payload"]) == raw
    assert len({p["prompt"].splitlines()[0] for p in data["profiles"].values()}) == 1
    for assigned in data["profiles"].values():
        assert assigned["inventory"]["objects"][0] == dict(name=NAME, archive=ensemble_science.OBJECT, sha256=pin)
    assert data["files"]["contract/ensemble_model.py"] == Path("deploy/ansible/files/ensemble_model.py").read_text()
    for module in ("hermes_scheduler_revision", "hermes_terminal_revision", "hermes_trial_binding"):
        key = "src/ambit/" + module + ".py"
        assert data["files"][key] == Path(key).read_text()
    assert data["files"]["contract/worker_policy.py"] == Path("deploy/ansible/files/common_worker_policy_v04.py").read_text()
    from src.ambit.workflow_agent_qualification import bind_archive_snapshot
    install = {"profiles": {p: {"prepared_sources": [DIRECT, STAGED, ensemble_science.OBJECT]} for p in "ABCD"}}
    install["profiles"]["C"]["prepared_sources"] = [DIRECT, STAGED]
    with pytest.raises(ValueError, match="choices in profile C"):
        bind_archive_snapshot(plan, data, install, Path.cwd())
    install["profiles"]["C"]["prepared_sources"].append(ensemble_science.OBJECT)
    bind_archive_snapshot(plan, data, install, Path.cwd())
    assert plan["forcing"] == data["input"]["payload"]
    assert json.loads(plan["files"]["contract/forcing.json"]) == dict(
        forcing_sha256=pin, converted_sha256=converted, archive_url=ensemble_science.OBJECT)
    for source in (STAGED, ensemble_science.OBJECT):
        assert {case["profile"] for case in plan["assignments"] if case["source"] == source} == set("ABCD")
