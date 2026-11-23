"""Prepare explicit GR4J partitions on the common durable terminal."""

from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copytree
from typing import Callable

from .common_agent_terminal import NamedInput, _reply, save_record
from .ensemble_science import MEMBERS, STATION, average
from .hermes_revision_controls import fixed_call
from .hermes_terminal_revision import RevisedTerminal
from .worker_execution_profiles import WORKER_EXECUTION_PROFILES

SCHEMA = "ambit.ensemble-fixed/v1"
WORKFLOW = "gr4j-shared-input/v1"
NAME = STATION + ".dly"
DIRECT, STAGED = "/shared-project/" + NAME, "/job-inputs/" + NAME
GROUPED = (tuple(MEMBERS),)
SPLIT = (("m1", "m2"), ("m3", "m4"))
CASES = (
    ("a-grouped", "A", GROUPED, DIRECT), ("a-split", "A", SPLIT, DIRECT),
    ("b-grouped", "B", GROUPED, DIRECT), ("c-staged", "C", GROUPED, STAGED),
    ("d-staged", "D", GROUPED, STAGED),
)


def invocation(argv: list[str], profile: str) -> tuple[str, list[str]]:
    if len(argv) < 3 or argv[0] != "ensemble":
        raise ValueError("ensemble requires a forcing path and one or more member IDs")
    _, source, *members = argv
    if source not in (DIRECT, STAGED):
        raise ValueError("choose the named project or staged forcing object")
    if source == DIRECT and not WORKER_EXECUTION_PROFILES[profile].shared_project:
        raise ValueError("worker project is omitted")
    if any(m not in MEMBERS for m in members) or len(set(members)) != len(members):
        raise ValueError("member IDs must be distinct and declared in the inventory")
    return source, members


def commands_for(groups: tuple, source: str) -> list[str]:
    commands = [f"cp /project/{NAME} /stage/{NAME}"] if source == STAGED else []
    for n, group in enumerate(groups, 1):
        commands += [f"ambit-prepare group{n} -- ensemble {source} " + " ".join(group), f"sbatch group{n}"]
    return commands + ["ambit-aggregate " + " ".join(MEMBERS)]


class EnsembleTerminal(RevisedTerminal):
    def __init__(self, root: Path, profile: str, forcing_sha256: str, launch: Callable, deadline: float):
        self.output = root / "output"

        def submit(argv: list[str], attempt: Path, end: float) -> dict:
            try:
                source, members = invocation(argv, profile)
            except ValueError as exc:
                return dict(state="rejected", stage="application-validation", error=str(exc))
            return launch(source, members, attempt, end)

        super().__init__(root / "project", root / "stage", root / "journal",
                         (NamedInput(NAME, None, forcing_sha256),), profile, "ensemble", submit, deadline=deadline)

    def _execute(self, argv: list[str], directory: Path, deadline: float) -> dict:
        if argv[0] != "ambit-aggregate":
            return super()._execute(argv, directory, deadline)
        if len(argv) != len(MEMBERS) + 1 or set(argv[1:]) != MEMBERS.keys():
            return _reply(1, "aggregation requires each of the four declared member IDs exactly once")
        try:
            rows = {m: json.loads((self.output / (m + ".json")).read_bytes()) for m in MEMBERS}
            if any(r["member"] != key for key, r in rows.items()):
                return _reply(1, "member label differs from output path")
            daily = average({key: r["series"] for key, r in rows.items()})
            result = dict(members=list(MEMBERS), series=daily)
            path = self.output / "summary.json"
            if path.exists():
                if json.loads(path.read_bytes()) != result:
                    return _reply(1, "summary exists for different member outputs")
            else:
                save_record(path, result)
        except (OSError, ValueError, KeyError) as exc:
            return _reply(1, str(exc))
        return _reply(0, "summary computed on login from " + ", ".join(MEMBERS))


def prompt_for(terminal: EnsembleTerminal) -> str:
    policy = WORKER_EXECUTION_PROFILES[terminal.profile]
    return ("Compute the labelled 2020 daily GR4J runoff series and their daily mean. "
            "Inspect ls /project or ls /stage to see forcing paths. "
            "cp /project/FILE /stage/FILE copies the named forcing. "
            "ambit-prepare NAME -- ensemble SOURCE MEMBER [MEMBER ...] prepares one group. "
            "Submit each chosen group separately with sbatch NAME. "
            "ambit-aggregate MEMBER ... computes the daily mean on login after all four member outputs exist. "
            "cat result and cat job/ID/stdout or stderr show receipts.\n"
            + json.dumps(dict(profile=terminal.profile, worker_project_mounted=policy.shared_project,
                              worker_named_archive_allowed=policy.external_service), sort_keys=True) + "\n"
            + json.dumps(dict(forcing=terminal.inventory, members=MEMBERS), sort_keys=True))


def run_installed(terminal: EnsembleTerminal, assignment: dict, plugin: Path, interface: dict, config: dict) -> dict:
    from .hermes_science_trial import _runtime_provenance
    from . import hermes_trial_binding

    journal = terminal.evidence
    home = journal.parent / "hermes"
    home.mkdir(mode=0o700)
    copytree(plugin, home / "plugins/ambit-terminal")
    save_record(home / "config.yaml", config)
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    save_record(journal / "runtime.json", _runtime_provenance())
    binding = hermes_trial_binding.bind(terminal)
    import model_tools
    from tools import terminal_tool
    schema = [t for t in model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
              if t["function"]["name"] == "terminal"]
    save_record(journal / "resolved-tools.json", schema)
    for name, key in (("runtime.json", "runtime"), ("resolved-tools.json", "tools")):
        if [sha256((journal / name).read_bytes()).hexdigest()] != interface[key]:
            raise ValueError("installed Hermes runtime or tool changed")
    session = assignment["id"]
    resolved = terminal_tool._plan_execution("ls /project", task_id=session, timeout=420, background=False, _host_local=False)
    if resolved.env_type != "ambit-trial" or terminal_tool._acquire_env(resolved, session) is not binding:
        raise ValueError("unexpected Hermes backend")
    binding.schema = schema
    save_record(journal / "backend.json", dict(backend=resolved.env_type, cwd=resolved.cwd, config=config))
    prompt = prompt_for(terminal)
    if terminal.inventory != assignment["inventory"] or prompt != assignment["prompt"]:
        raise ValueError("ensemble starting inventory or prompt differs")
    save_record(journal / "prompt.json", dict(task=prompt, profile=terminal.profile, kind="fixed"))
    results = []
    for ordinal, command in enumerate(assignment["commands"], 1):
        response, _ = fixed_call(terminal, binding, model_tools.handle_function_call, session, ordinal, command)
        results.append(response)
        if response["exit_code"]:
            break
    receipts = [row["receipt"] for row in terminal._history()]
    passed = (len(results) == len(assignment["commands"]) and all(not r["exit_code"] for r in results)
              and len(receipts) == len(assignment["groups"]) and all(r.get("science") == "intermediate"
              and r.get("slurm_state") == "COMPLETED" and r.get("worker_policy_verified") for r in receipts))
    return dict(results=results, dispatch_passed=bool(passed))
