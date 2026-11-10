from __future__ import annotations

from dataclasses import replace

import pytest

from src.ambit.controller_capture_fault_controls import validate_collector, verify_pause_evidence
from tests.ambit.test_controller_capture import subject


def collector():
    value = subject(pid=4321)
    return replace(value, proc_status=value.proc_status.replace(b"39200065", b"0"),
                   proc_stat=value.proc_stat.replace(b") S 0 ", b") S 999 ", 1))


def test_collector_target_requires_lifetime_digest_parent_and_context():
    value = collector()
    validate_collector(value, collector_pid=4321, collector_sha256="a" * 64, receiver_pid=999,
                       boot_id=value.boot_id, source_host=value.source_host)
    for changes in ({"collector_pid": 4322}, {"collector_sha256": "b" * 64}, {"receiver_pid": 998}, {"boot_id": "other"}):
        args = dict(collector_pid=4321, collector_sha256="a" * 64, receiver_pid=999, boot_id=value.boot_id, source_host=value.source_host)
        with pytest.raises(ValueError): validate_collector(value, **{**args, **changes})
    with pytest.raises(ValueError):
        validate_collector(subject(pid=4321), collector_pid=4321, collector_sha256="a" * 64, receiver_pid=0,
                           boot_id=value.boot_id, source_host=value.source_host)


def pause():
    before = collector()
    stopped = replace(before, proc_stat=before.proc_stat.replace(b") S ", b") T ", 1))
    return {"schema_version": "ambit.controller-collector-pause/v0.1", "collector": before.document(),
            "stopped_collector": stopped.document(), "resumed_collector": before.document(),
            "receiver_pid": 999, "stopped_boottime_ns": 100, "release_boottime_ns": 110,
            "work_done_boottime_ns": 140, "resume_requested_boottime_ns": 150, "pidfd_signalling": True}


def test_pause_replay_requires_continuous_identity_and_stress_inside_pause():
    evidence = pause()
    value = collector()
    verify_pause_evidence(evidence, collector_pid=value.pid, collector_sha256=value.executable_sha256,
                          boot_id=value.boot_id, source_host=value.source_host)
    for changed in ({"work_done_boottime_ns": 160}, {"stopped_boottime_ns": 120}, {"pidfd_signalling": False},
                    {"stopped_collector": value.document()}, {"resumed_collector": replace(value, proc_stat=value.proc_stat.replace(b"4242", b"4243")).document()}):
        with pytest.raises(ValueError):
            verify_pause_evidence({**evidence, **changed}, collector_pid=value.pid, collector_sha256=value.executable_sha256,
                                  boot_id=value.boot_id, source_host=value.source_host)


def test_pidfd_open_refuses_reused_numeric_pid_and_closes_its_descriptor(monkeypatch):
    import src.ambit.controller_capture_fault_controls as module
    observed = iter((subject(), subject(ticks=4243)))
    closed = []
    monkeypatch.setattr(module, "observe_controller_process", lambda **kwargs: next(observed))
    monkeypatch.setattr(module.os, "pidfd_open", lambda *args: 77, raising=False)
    monkeypatch.setattr(module.os, "close", lambda descriptor: closed.append(descriptor))
    monkeypatch.setattr(module.select, "select", lambda *args: ([], [], []))
    with pytest.raises(ValueError, match="changed"):
        module.PinnedProcess.open(1234)
    assert closed == [77]


def test_exited_pidfd_cannot_be_used_to_signal_a_reused_numeric_pid(monkeypatch):
    import src.ambit.controller_capture_fault_controls as module
    sent = []
    monkeypatch.setattr(module.select, "select", lambda *args: ([77], [], []))
    monkeypatch.setattr(module.signal, "pidfd_send_signal", lambda *args: sent.append(args), raising=False)
    with pytest.raises(ValueError, match="exited"):
        module.PinnedProcess(77, subject()).send(module.signal.SIGSTOP)
    assert sent == []
