from __future__ import annotations

import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit import controller_credential_capture as adapter
from src.ambit.controller_capture import _canonical
from src.ambit.controller_process_capture import _manifest
from src.ambit.storage.json_credential_context_configuration import encode_credential_classification_manifest
from tests.ambit.test_controller_capture import store, subject
from tests.ambit.test_credential_context_capture_run import _manifest as classification, _proc


class Backend(adapter.ControllerCredentialBackend):
    def __init__(self, proc, frozen):
        self.proc_root = proc
        self.frozen = frozen
        self.observations = iter([subject(), subject()])
        self.clock = iter([100, 200, 300])

    def observe(self, pid):
        assert pid == 1234
        return next(self.observations)

    def now(self):
        return next(self.clock)

    def utc_now(self):
        return self.frozen.created_at_utc


def setup(tmp_path):
    tmp_path.chmod(0o700)
    captured, frozen = store(tmp_path)
    captured.runtime_sha256 = "d" * 64
    captured.enroll(run_id=frozen.run_id, subject=subject(), requester_uid=os.getuid())
    policy = tmp_path / "classification.json"
    payload = encode_credential_classification_manifest(classification())
    captured._write(policy, payload)
    backend = Backend(_proc(tmp_path), frozen)
    arguments = dict(store=captured, run_id=frozen.run_id, classification=policy,
                     classification_sha256=hashlib.sha256(payload).hexdigest(),
                     destination=tmp_path / "credentials", runtime_sha256="e" * 64,
                     snapshot_sequence=1, backend=backend)
    return captured, backend, arguments


def replay(captured, arguments, receipt):
    return adapter.verify_controller_credentials(store=captured, directory=arguments["destination"],
        expected_manifest_sha256=receipt["manifest_sha256"], runtime_sha256="e" * 64)


@pytest.mark.parametrize("empty", [False, True])
def test_snapshot_replays_exact_enrollment_without_secrets_or_continuous_claim(tmp_path, empty):
    captured, backend, arguments = setup(tmp_path)
    if empty:
        (backend.proc_root / "1234/environ").write_bytes(b"PATH=/usr/bin\0")
    receipt = adapter.capture_controller_credentials(**arguments)
    files = {p: p.stat().st_mtime_ns for p in arguments["destination"].rglob("*") if p.is_file()}
    assert replay(captured, arguments, receipt) == receipt
    assert files == {p: p.stat().st_mtime_ns for p in files}
    assert receipt["annotation_count"] == (0 if empty else 1)
    assert receipt["coverage"] == "declared-environment-presence-single-process-snapshot"
    assert receipt["continuous_coverage"] is False
    assert receipt["descendant_coverage"] is False
    assert receipt["full_workflow_qualified"] is False
    assert b"never-record-this-secret" not in b"".join(p.read_bytes() for p in files)


@pytest.mark.parametrize("change", ["host", "boot", "pid", "start", "uid", "cgroup", "path", "exec", "gid"])
def test_changed_subject_prevents_outer_publication(tmp_path, change):
    captured, backend, arguments = setup(tmp_path)
    observed = subject()
    changes = {
        "host": replace(observed, source_host="other"),
        "boot": replace(observed, boot_id="40a16cbe-0803-4d0f-ae2b-b21eb259787a"),
        "pid": subject(pid=1235), "start": subject(ticks=4243),
        "uid": replace(observed, proc_status=observed.proc_status.replace(b"Uid:\t39200065\t39200065\t39200065\t39200065", b"Uid:\t1\t1\t1\t1")),
        "cgroup": replace(observed, cgroup_id=43),
        "path": replace(observed, proc_cgroup=b"0::/other\n"),
        "exec": replace(observed, executable_sha256="f" * 64),
        "gid": replace(observed, proc_status=observed.proc_status.replace(b"Gid:\t39200065\t39200065\t39200065\t39200065", b"Gid:\t1\t1\t1\t1")),
    }
    backend.observations = iter([observed, changes[change]])
    with pytest.raises(ValueError, match="subject"):
        adapter.capture_controller_credentials(**arguments)
    assert not (arguments["destination"] / "SHA256SUMS").exists()
    assert (arguments["destination"] / "failure.json").is_file()


def test_exec_since_enrollment_is_allowed_but_is_not_success_evidence(tmp_path):
    captured, backend, arguments = setup(tmp_path)
    backend.observations = iter([replace(subject(), executable_sha256="f" * 64)] * 2)
    receipt = adapter.capture_controller_credentials(**arguments)
    assert replay(captured, arguments, receipt)["execution_success"] == "not-established"


def test_changed_classification_is_rejected_before_capture(tmp_path):
    _captured, _backend, arguments = setup(tmp_path)
    arguments["classification_sha256"] = "f" * 64
    with pytest.raises(ValueError, match="classification"):
        adapter.capture_controller_credentials(**arguments)
    assert not arguments["destination"].exists()


def test_annotation_clock_must_be_inside_capture_interval(tmp_path):
    _captured, backend, arguments = setup(tmp_path)
    backend.clock = iter([100, 400, 300])
    with pytest.raises(ValueError, match="interval"):
        adapter.capture_controller_credentials(**arguments)
    assert not (arguments["destination"] / "SHA256SUMS").exists()


def test_empty_inner_read_followed_by_subject_exit_cannot_publish_absence(tmp_path):
    _, backend, arguments = setup(tmp_path)
    (backend.proc_root / '1234/environ').write_bytes(b'')
    count = 0
    def observe(pid):
        nonlocal count
        count += 1
        if count == 2:
            raise ProcessLookupError(3, 'never-record-this-secret')
        return subject()
    backend.observe = observe
    with pytest.raises(ProcessLookupError):
        adapter.capture_controller_credentials(**arguments)
    root = arguments['destination']
    inner = json.loads((root / 'native/credential-context.json').read_bytes())
    assert inner['annotations'] == []
    assert not (root / 'SHA256SUMS').exists()
    assert not (root / 'summary.json').exists()
    failure = json.loads((root / 'failure.json').read_bytes())
    assert failure == {'failure_code': 'credential-snapshot-incomplete', 'sampling_phase': 'observe-after',
                       'error_type': 'ProcessLookupError', 'errno': 3}
    assert b'never-record-this-secret' not in (root / 'failure.json').read_bytes()


def reseal(captured, root):
    marker = root / "SHA256SUMS"
    marker.chmod(0o600)
    marker.write_bytes(_manifest(root, captured.trusted_uid))
    marker.chmod(0o400)
    return hashlib.sha256(marker.read_bytes()).hexdigest()


def test_resealed_foreign_subject_is_rejected_semantically(tmp_path):
    captured, _backend, arguments = setup(tmp_path)
    receipt = adapter.capture_controller_credentials(**arguments)
    proof = arguments["destination"] / "sampling.json"
    document = json.loads(proof.read_bytes())
    document["before"] = replace(subject(), cgroup_id=43).document()
    proof.chmod(0o600)
    proof.write_bytes(_canonical(document))
    proof.chmod(0o400)
    receipt["manifest_sha256"] = reseal(captured, arguments["destination"])
    with pytest.raises(ValueError, match="subject"):
        replay(captured, arguments, receipt)


def test_changed_enrollment_cannot_be_hidden_by_resealing_snapshot(tmp_path):
    captured, _backend, arguments = setup(tmp_path)
    receipt = adapter.capture_controller_credentials(**arguments)
    original = captured._root(arguments["run_id"]) / "enrollment.json"
    document = json.loads(original.read_bytes())
    document["subject"] = replace(subject(), executable_sha256="f" * 64).document()
    original.chmod(0o600)
    original.write_bytes(_canonical(document))
    original.chmod(0o400)
    with pytest.raises(ValueError, match="enrollment"):
        replay(captured, arguments, receipt)


@pytest.mark.parametrize("field,value", [
    ("run_id", "other-run"), ("cluster_name", "other-cluster"),
    ("node_name", "other-host"), ("snapshot_sequence", 2), ("target_cgroup_id", 43),
    ("captured_at_utc", "2030-01-01T00:00:00.000000Z"),
    ("annotation", "undeclared-token"),
])
def test_resealed_native_package_cannot_substitute_run_scope_time_or_policy(tmp_path, field, value):
    captured, _backend, arguments = setup(tmp_path)
    receipt = adapter.capture_controller_credentials(**arguments)
    native = arguments["destination"] / "native"
    snapshot = native / "credential-context.json"
    document = json.loads(snapshot.read_bytes())
    if field == "annotation":
        document["annotations"][0]["carrier_label"] = value
    else:
        document[field] = value
    snapshot.write_bytes(_canonical(document))
    from src.ambit.credential_context_capture_run import _manifest as native_manifest
    (native / "SHA256SUMS").write_bytes(native_manifest({p.name: p.read_bytes() for p in native.iterdir() if p.name != "SHA256SUMS"}))
    receipt["manifest_sha256"] = reseal(captured, arguments["destination"])
    with pytest.raises(ValueError, match="binding|policy"):
        replay(captured, arguments, receipt)


def test_replay_does_not_accept_an_unpinned_marker_or_weaken_custody(tmp_path):
    captured, _backend, arguments = setup(tmp_path)
    receipt = adapter.capture_controller_credentials(**arguments)
    with pytest.raises(ValueError, match="manifest"):
        replay(captured, arguments, {**receipt, "manifest_sha256": "f" * 64})
    (arguments["destination"] / "native/credential-context.json").chmod(0o666)
    with pytest.raises(ValueError, match="unsafe"):
        replay(captured, arguments, receipt)


def test_admin_cli_captures_and_replays_with_explicit_enrollment_producer(tmp_path, monkeypatch, capsys):
    from src.ambit import controller_capture_cli as cli
    captured, backend, arguments = setup(tmp_path)
    monkeypatch.setattr(adapter, "ControllerCredentialBackend", lambda: backend)
    monkeypatch.setattr(cli, "_configuration", lambda args: captured)
    monkeypatch.setattr(cli, "require_pinned_runtime", lambda *args: None)
    common = ["--registry-root", str(tmp_path / "registry"), "--capture-root", str(captured.root),
              "--runtime", str(tmp_path / "runtime.pyz"), "--runtime-sha256", "e" * 64,
              "--capture-runtime-sha256", "d" * 64, "--python-sha256", "f" * 64]
    assert cli.main(["capture-credentials", *common, "--run-id", arguments["run_id"],
                     "--classification", str(arguments["classification"]),
                     "--classification-sha256", arguments["classification_sha256"],
                     "--destination", str(arguments["destination"])]) == 0
    result = json.loads(capsys.readouterr().out)
    assert cli.main(["verify-credentials", *common, "--directory", str(arguments["destination"]),
                     "--manifest-sha256", result["manifest_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out) == result
