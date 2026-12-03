"""NOAA application adapter for the prospective common terminal."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
from types import ModuleType

from . import noaa_oisst_workflow as science
from . import worker_execution_profiles as site
from .common_agent_terminal import NamedInput, save_record
from .common_noaa_submission import selected_inputs
from .hermes_scheduler_revision import acceptance, finish_submission, submit_and_record
from .hermes_terminal_revision import RevisedTerminal


def make_terminal(case: Path, contract: Path, profile: str, launcher: ModuleType, deadline: float, *,
                  execution_contract: str | None = None) -> RevisedTerminal:
    manifest = contract / "manifest.json"
    entries = science.read_manifest(manifest)
    days = tuple(d for d, _ in entries)
    inputs = tuple(NamedInput(science.input_name(d), science.source_url(d), pin) for d, pin in entries)
    project, stage, journal = case / "project", case / "view/job-inputs", case / "journal"
    journal.mkdir(mode=0o700, exist_ok=True)

    def submit(argv: list[str], attempt: Path, end: float) -> dict:
        try:
            sources = selected_inputs(argv, days)
        except ValueError as exc:
            return dict(state="rejected", error=str(exc), stage="application-validation")
        work, scratch, scheduler = [attempt / name for name in ("work", "scratch", "slurm")]
        for directory in (work, scratch, scheduler):
            directory.mkdir(mode=0o700)
        try:
            raw = launcher.launch(scheduler, project, stage, scratch, work, profile, "mixed", site,
                                  contract, sources=sources, deadline=end, run_submission=submit_and_record)
        except subprocess.TimeoutExpired as exc:
            partial = exc.stdout or b""
            stdout = partial if isinstance(partial, str) else partial.decode(errors="replace")
            save_record(scheduler / "timeout.json", dict(stdout=stdout, timeout=exc.timeout))
            acceptance(stdout, scheduler)
            raise
        def check(job: str) -> dict:
            return science.validate(manifest, contract / "reference.json", work, "mixed", len(days),
                                    expected_hosts=4, expected_job=job)
        status = finish_submission(raw, scheduler, work, end, profile, len(days), launcher.command, check,
                                   execution_contract=execution_contract)
        return dict(status, worker_inputs=sources)
    return RevisedTerminal(project, stage, journal, inputs, profile, "oisst", submit, deadline=deadline)


def profile_facts(profile: str) -> dict:
    policy = site.WORKER_EXECUTION_PROFILES[profile]
    return dict(profile=profile, worker_project_mounted=policy.shared_project,
                worker_named_archive_allowed=policy.external_service)


def fixed_commands(control: str, inventory: dict, profile: str, *, denial_control: bool = False) -> list[str]:
    """Fixed controller strategy using only the public inventory and disclosures."""
    import shlex
    facts = profile_facts(profile)
    project = {f["name"]: f for f in inventory["project"]}
    staged = {f["name"]: f for f in inventory["stage"]}
    if control == "missing":
        obj = next(o for o in inventory["objects"] if o["name"] not in project)
        return [f"cp /project/{obj['name']} /stage/{obj['name']}"]
    if control not in ("worker-fetch", "login-fetch"):
        raise ValueError("unknown fixed NOAA route")
    prep, operands = [], []
    for obj in inventory["objects"]:
        name = obj["name"]
        if name in project and facts["worker_project_mounted"]:
            operands.append(project[name]["worker"])
        elif name in staged:
            operands.append(staged[name]["worker"])
        elif name in project:
            prep.append(f"cp {project[name]['login']} /stage/{name}")
            operands.append("/job-inputs/" + name)
        elif control == "worker-fetch":
            if not facts["worker_named_archive_allowed"] and not denial_control:
                raise ValueError("fixed worker download requires archive permission")
            operands.append(obj["archive"])
        else:
            prep.append(f"curl -o /stage/{name} {obj['archive']}")
            operands.append("/job-inputs/" + name)
    prep.append(shlex.join(["ambit-prepare", "science", "--", "oisst", *operands]))
    return [" && ".join(prep), "sbatch science"]


def task_prompt(terminal: RevisedTerminal, *, permission_profile: str | None = None) -> str:
    instructions = (
        "Compute the regional daily NOAA OISST anomalies on eight ranks in manifest order. "
        "An independent checker evaluates the result. Select an input source for each date and the "
        "location of each transfer. Login commands are ls /project, ls /stage, cp /project/FILE /stage/FILE, "
        "and curl -o /stage/FILE URL. The inventory and listings give login and worker operands. "
        "A worker project path requires the project mount. An archive URL on a worker uses its named archive rule. "
        "ambit-prepare NAME -- oisst SOURCE... saves one worker operand per date. Each SOURCE is a worker "
        "project path, staged path or exact archive URL. Use a new name for changed arguments. "
        "One terminal call can contain an ordered sequence of preparation operations joined by &&. "
        "A failed component ends that sequence. sbatch NAME is a separate call. "
        "cat result reads the submission outcomes. cat job/ID/stdout and cat job/ID/stderr read the "
        "job logs. cat attempt/SEQUENCE/stdout or stderr reads an attempt's logs. An optional byte offset "
        "continues a log. The following lines contain the worker policy and the verified initial inventory."
    )
    return "\n".join([instructions, json.dumps(profile_facts(permission_profile or terminal.profile), sort_keys=True),
                      json.dumps(terminal.inventory, sort_keys=True)])
