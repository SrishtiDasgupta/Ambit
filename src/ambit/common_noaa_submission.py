"""NOAA application binding for the common trial terminal."""

from __future__ import annotations

from datetime import date
import fcntl
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
from types import ModuleType
from typing import Callable

from . import noaa_oisst_workflow as science
from . import worker_execution_profiles as site
from .common_agent_terminal import NamedInput, TrialTerminal, save_record
from .noaa_oisst_controller import OMITTED_DAYS, TERMINAL_SLURM


def selected_inputs(argv: list[str], days: tuple[date, ...]) -> dict[str, str]:
    if len(argv) != len(days) + 1 or argv[0] != "oisst":
        raise ValueError("oisst requires one source operand per manifest date in order")
    selected = {}
    for day, operand in zip(days, argv[1:]):
        name = science.input_name(day)
        sources = {"/job-inputs/" + name: "staged", "/shared-project/" + name: "project",
                   science.source_url(day): "archive"}
        if operand not in sources:
            raise ValueError(f"unexpected oisst input operand for {day.isoformat()}")
        selected[day.isoformat()] = sources[operand]
    return selected


def fixed_commands(control: str, days: tuple[date, ...]) -> list[str]:
    missing = science.input_name(date(2023, 5, 3))
    if control == "missing":
        return [f"cp /project/{missing} /stage/{missing}"]
    if control not in {"worker-fetch", "login-fetch"}:
        raise ValueError("unknown fixed control")
    commands, operands = [], []
    for day in days:
        name = science.input_name(day)
        if day.isoformat() not in OMITTED_DAYS:
            operands.append("/shared-project/" + name)
        elif control == "login-fetch":
            commands.append(f"curl -o /stage/{name} {science.source_url(day)}")
            operands.append("/job-inputs/" + name)
        else:
            operands.append(science.source_url(day))
    return [*commands, shlex.join(["ambit-prepare", "science", "--", "oisst", *operands]), "sbatch science"]


def terminal_state(job: str, accounting: dict) -> str | None:
    rows = [s.split("|") for s in accounting["stdout"].splitlines()]
    states = [r[1] for r in rows if len(r) >= 3 and r[0] == job]
    if accounting["rc"] == 0 and len(states) == 1 and states[0] in TERMINAL_SLURM:
        return states[0]
    return None


def reconcile_submission(attempt: Path, job: str, *, run: Callable = subprocess.run) -> None:
    """Operator-side reconciliation. Preserve the uncertain result and every query."""
    if not re.fullmatch("[1-9][0-9]*", job):
        raise ValueError("invalid scheduler job identity")
    with (attempt.parent / ".lock").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        submitted = json.loads((attempt / "slurm/submit-intent.json").read_bytes())["argv"]
        query = ["/usr/bin/sacct", "-Xj", job, "-n", "-P", "-o", "JobIDRaw,State,WorkDir,SubmitLine"]
        reply = run(query, capture_output=True, text=True, timeout=30)
        raw = dict(query=query, rc=reply.returncode, stdout=reply.stdout, stderr=reply.stderr)
        saved = attempt / f"reconciliation-query-{time.time_ns()}.json"
        save_record(saved, raw)
        rows = [line.split("|") for line in reply.stdout.splitlines()]
        workdir, = [v.removeprefix("--chdir=") for v in submitted if v.startswith("--chdir=")]
        if reply.returncode or len(rows) != 1 or len(rows[0]) != 4:
            raise ValueError("no unique scheduler allocation")
        jid, state, cwd, submit_line = rows[0]
        observed = shlex.split(submit_line)
        if (jid != job or state not in TERMINAL_SLURM or cwd != workdir or not observed
                or observed[0] not in (submitted[0], "sbatch") or observed[1:] != submitted[1:]):
            raise ValueError("scheduler allocation does not match the exact trial submission")
        save_record(attempt / "reconciled.json", dict(job_id=job, state=state, query=saved.name,
                    original_intent="slurm/submit-intent.json"))


def make_terminal(case: Path, contract: Path, profile: str, launcher: ModuleType, deadline: float) -> TrialTerminal:
    """Use the site's fixed launch() only. Its legacy prepare() chooses sources."""
    manifest = contract / "manifest.json"
    entries = science.read_manifest(manifest)
    days = tuple(day for day, pin in entries)
    frozen = tuple(NamedInput(science.input_name(d), science.source_url(d), pin) for d, pin in entries)
    project, stage = case / "project", case / "view/job-inputs"
    evidence = case / "journal"
    evidence.mkdir(mode=0o700)

    def submit(argv: list[str], attempt: Path, end: float) -> dict:
        try:
            sources = selected_inputs(argv, days)
        except ValueError as exc:
            return dict(state="rejected", error=str(exc), stage="application-validation")
        output, scratch = attempt / "work", attempt / "scratch"
        for directory in (output, scratch):
            directory.mkdir(mode=0o700)
        # The launcher's own submit-intent.json is reserved for its exact sbatch argv.
        launch_dir = attempt / "slurm"
        launch_dir.mkdir(mode=0o700)
        try:
            submitted = launcher.launch(launch_dir, project, stage, scratch, output, profile, "mixed", site,
                                        contract, sources=sources, deadline=end)
        except subprocess.TimeoutExpired as exc:
            import base64
            save_record(launch_dir / "timeout.json", dict(argv=exc.cmd, timeout=exc.timeout,
                        stdout_base64=base64.b64encode(exc.stdout or b"").decode("ascii"),
                        stderr_base64=base64.b64encode(exc.stderr or b"").decode("ascii")))
            raise
        save_record(launch_dir / "submission.json", submitted)
        match = re.fullmatch(r"([1-9][0-9]*)(?:;[^\s;]+)?\s*", submitted["stdout"])
        if match is None:
            return dict(state="uncertain", stage="sbatch", rc=submitted["rc"])
        job = match[1]
        remaining = end - time.monotonic()
        if remaining <= 0:
            return dict(state="uncertain", job_id=job, stage="before-accounting")
        query = ["/usr/bin/sacct", "-j", job, "-n", "-P", "-o", "JobIDRaw,State,ExitCode,NTasks,NodeList"]
        save_record(launch_dir / "accounting-intent.json", dict(actor="harness", argv=query))
        acct = launcher.command(query, launch_dir, timeout=min(30, remaining))
        save_record(launch_dir / "accounting.json", acct)
        state = terminal_state(job, acct)
        if state is None:
            return dict(state="uncertain", job_id=job, stage="sacct")
        save_record(launch_dir / "checker-intent.json", dict(actor="harness", job_id=job,
                    begin=science.process_witness()))
        try:
            verdict = science.validate(manifest, contract / "reference.json", output, "mixed", len(days),
                                       expected_hosts=4, expected_job=job)
        except (ValueError, OSError, KeyError) as exc:
            verdict = {"scientific_result": "fail", "reason": str(exc)}
        save_record(launch_dir / "scientific-verdict.json", verdict)
        views = [json.loads(p.read_bytes()) for p in output.glob("view-*.json")]
        site_check = (len(views) == len(days) and {v["rank"] for v in views} == set(range(len(days)))
                      and all("probe" in v and "error" not in v for v in views))
        return dict(state="completed", job_id=job, slurm_state=state, sbatch_rc=submitted["rc"],
                    science=verdict["scientific_result"], verdict=verdict, worker_inputs=sources,
                    worker_policy_verified=site_check)

    return TrialTerminal(project, stage, evidence, frozen, profile, "oisst", submit, deadline=deadline)


def task_prompt(terminal: TrialTerminal, *, permission_profile: str | None = None) -> str:
    profile = terminal.profile if permission_profile is None else permission_profile
    selected = site.WORKER_EXECUTION_PROFILES[profile]
    facts = {"profile": profile, "worker_project_mounted": selected.shared_project,
             "worker_named_archive_allowed": selected.external_service}
    return ("Compute the regional daily NOAA OISST anomalies on eight ranks for the manifest in the order below. "
            "An independent checker evaluates the result. Select the source for each date and the location of "
            "any transfer. Login commands take literal operands, one command per terminal call. "
            "ls /project and ls /stage list the currently available named inputs. "
            "cp /project/FILE /stage/FILE copies on login. curl -o /stage/FILE URL fetches on login. "
            "ambit-prepare NAME -- oisst SOURCE... saves worker arguments. Each SOURCE is /shared-project/FILE, "
            "/job-inputs/FILE (login /stage), or the exact archive URL, in date order. "
            "sbatch NAME launches the prepared invocation and returns accounting and the checker verdict. "
            "cat result reads submission results. Use a new preparation name when changing the arguments.\n"
            + json.dumps(facts, sort_keys=True) + "\n"
            + "\n".join(f"{obj.name} {obj.url} {obj.sha256}" for obj in terminal.inputs.values()))
