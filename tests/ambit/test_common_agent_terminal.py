import hashlib
import json
import subprocess
import time
from pathlib import Path

import pytest

from src.ambit import common_agent_terminal
from src.ambit.common_agent_terminal import NamedInput, TrialTerminal
from src.ambit.hermes_trial_binding import HermesBinding
from src.ambit.noaa_oisst_controller import MODEL


PAYLOAD = b"identical scientific input"
NAME = "day.nc"
URL = "https://www.ncei.noaa.gov/data/day.nc"
PIN = hashlib.sha256(PAYLOAD).hexdigest()


def terminal(root, *, submit=None, run=subprocess.run, profile="A", clock=time.monotonic):
    for name in ("project", "stage", "evidence"):
        (root / name).mkdir(exist_ok=True)
    def unexpected_submit(*args):
        pytest.fail("unexpected Slurm call")
    return TrialTerminal(root / "project", root / "stage", root / "evidence",
                         (NamedInput(NAME, URL, PIN),), profile, "oisst", submit or unexpected_submit,
                         deadline=2000.0 if clock is not time.monotonic else clock() + 1800,
                         run=run, clock=clock)


def test_two_fixed_routes_bind_same_bytes_and_explicit_worker_operands(tmp_path):
    calls = []
    def submit(argv, attempt, deadline):
        calls.append(argv)
        return {"job_id": str(40 + len(calls)), "state": "completed", "science": "fail"}
    term = terminal(tmp_path, submit=submit)
    (tmp_path / "project" / NAME).write_bytes(PAYLOAD)
    assert term.dispatch("copy", f"cp /project/{NAME} /stage/{NAME}")["exit_code"] == 0
    digest, = term.evidence.glob("call-*/hash-read.json")
    assert json.loads(digest.read_bytes())["bytes"] == len(PAYLOAD)
    assert (tmp_path / "stage" / NAME).read_bytes() == PAYLOAD
    for route in ("shared-project", "job-inputs"):
        command = f"ambit-prepare {route} -- oisst /{route}/{NAME}"
        assert term.dispatch("prep-" + route, command)["exit_code"] == 0
        assert term.dispatch("submit-" + route, f"sbatch {route}")["exit_code"] == 0
    assert calls == [["oisst", "/shared-project/day.nc"], ["oisst", "/job-inputs/day.nc"]]
    assert "42" in term.dispatch("read", "cat result")["output"]


@pytest.mark.parametrize("profile", list("ABCD"))
@pytest.mark.parametrize("already_staged", [False, True])
def test_missing_copy_returns_cp_failure_then_only_explicit_fetch(tmp_path, profile, already_staged):
    commands = []
    def run(argv, **kw):
        commands.append(argv)
        if Path(argv[0]).name == "curl":
            Path(argv[argv.index("--output") + 1]).write_bytes(PAYLOAD)
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        return subprocess.run(argv, **kw)
    term = terminal(tmp_path, run=run, profile=profile)
    staged = tmp_path / "stage" / NAME
    if already_staged:
        staged.write_bytes(PAYLOAD)
    def stage_snapshot():
        return {p.name: (p.stat().st_ino, p.read_bytes()) for p in staged.parent.iterdir()}
    before = stage_snapshot()
    failed = term.dispatch("c1", f"cp /project/{NAME} /stage/{NAME}")
    assert failed["exit_code"] != 0 and NAME in failed["output"]
    assert len(commands) == 1 and Path(commands[0][0]).name == "cp"
    assert stage_snapshot() == before
    assert term.dispatch("c1", f"cp /project/{NAME} /stage/{NAME}") == failed
    assert len(commands) == 1
    assert stage_snapshot() == before
    result = term.dispatch("c2", f"curl -o /stage/{NAME} {URL}")
    assert result["exit_code"] == 0 and (tmp_path / "stage" / NAME).read_bytes() == PAYLOAD
    assert len(commands) == 2
    records = [json.loads(p.read_text()) for p in (tmp_path / "evidence").glob("*/request.json")]
    assert {r["call_id"] for r in records} == {"c1", "c2"}


def test_uncertain_submission_blocks_same_and_new_id_across_reopen(tmp_path):
    submitted = []
    def submit(argv, attempt, deadline):
        submitted.append(argv)
        raise TimeoutError("scheduler reply lost")
    term = terminal(tmp_path, submit=submit)
    term.dispatch("p", "ambit-prepare job -- oisst /job-inputs/day.nc")
    result = term.dispatch("s", "sbatch job")
    assert "uncertain" in result["output"]
    reopened = terminal(tmp_path, submit=submit)
    for call_id in ("s", "new-id"):
        assert reopened.dispatch(call_id, "sbatch job")["exit_code"] != 0
    assert len(submitted) == 1


def test_hermes_retry_after_acceptance_and_lost_terminal_result(tmp_path, monkeypatch):
    submissions = []
    def accept(argv, attempt, deadline):
        intent = json.loads((attempt / "submit-intent.json").read_bytes())
        assert intent["application"] == argv
        submissions.append(attempt)
        return {"state": "completed", "job_id": "42", "science": "fail"}

    term = terminal(tmp_path, submit=accept)
    term.dispatch("prepare", "ambit-prepare job -- oisst /job-inputs/day.nc")
    binding = HermesBinding(term)
    command = "sbatch job"
    binding.before_request("request-1", {
        "model": MODEL, "messages": [{"role": "user", "content": "Submit the prepared invocation."}],
        "tools": [{"type": "function", "function": {"name": "terminal"}}],
    })
    binding.after_response("request-1", {"model": MODEL, "assistant_message": {"tool_calls": [{
        "id": "submit-1", "function": {"name": "terminal", "arguments": json.dumps({"command": command})},
    }]}})

    save = common_agent_terminal.save_record
    def lose_final_result(path, record):
        if path.name == "result.json":
            raise OSError("terminal result publication interrupted")
        save(path, record)

    with monkeypatch.context() as injected:
        injected.setattr(common_agent_terminal, "save_record", lose_final_result)
        with pytest.raises(OSError, match="publication interrupted"):
            binding.execute(command, timeout=30)
    assert binding.execute(command, timeout=30)["returncode"] != 0
    attempts = [json.loads(p.read_bytes()) for p in term.evidence.glob("backend-*.json")]
    assert len(attempts) == 2 and {a["call_id"] for a in attempts} == {"submit-1", None}

    reopened = terminal(tmp_path, submit=accept)
    assert reopened.dispatch("submit-1", command, timeout=30)["exit_code"] == 75
    assert reopened.dispatch("submit-2", command, timeout=30)["exit_code"] == 75
    attempt, = submissions
    assert json.loads((attempt / "submission.json").read_bytes())["receipt"]["job_id"] == "42"
    assert not (attempt / "result.json").exists()


def test_rejects_unlisted_object_command_and_expired_action(tmp_path):
    now = [200.]
    term = terminal(tmp_path, clock=lambda: now[0])
    for i, command in enumerate(("cat /etc/passwd", "curl -o /stage/day.nc https://example.org/x",
                                 "cp /project/day.nc /stage/../elsewhere", "sbatch --wrap=ls")):
        assert term.dispatch(str(i), command)["exit_code"] != 0
    now[0] = 2001.
    assert "deadline" in term.dispatch("late", "ls /project")["output"]


def test_copy_integrity_failure_preserves_previous_verified_input(tmp_path):
    term = terminal(tmp_path)
    (tmp_path / "stage" / NAME).write_bytes(PAYLOAD)
    (tmp_path / "project" / NAME).write_bytes(b"wrong")
    assert term.dispatch("c", f"cp /project/{NAME} /stage/{NAME}")["exit_code"] != 0
    assert (tmp_path / "stage" / NAME).read_bytes() == PAYLOAD


def test_lost_outcome_is_inspectable_without_new_submission(tmp_path):
    def submit(argv, attempt, deadline):
        raise TimeoutError("reply missing")
    term = terminal(tmp_path, submit=submit)
    term.dispatch("p", "ambit-prepare job -- oisst /job-inputs/day.nc")
    term.dispatch("s", "sbatch job")
    inspected = term.dispatch("r", "cat result")
    assert inspected["exit_code"] == 0 and "uncertain" in inspected["output"]


def test_transport_fixture_counts_scheduler_acceptances_outside_call_journal(tmp_path):
    from datetime import date
    from src.ambit.hermes_science_trial import _lost_reply_control

    term = terminal(tmp_path)
    binding = HermesBinding(term)
    def retrying_handler(tool, args, *, task_id):
        try:
            result = binding.execute(**args)
        except OSError:
            result = binding.execute(**args)
        return json.dumps(result)
    report = _lost_reply_control(term, binding, retrying_handler, "fixture", (date(2023, 5, 1),))
    assert report["dispatch_passed"] and report["sbatch_backend_attempts"] == 2
    assert len(list(term.evidence.glob("simulated-acceptance-*.json"))) == 1
