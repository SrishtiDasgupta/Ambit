"""TaskSpec — typed representation of a task descriptor loaded from YAML.

A TaskSpec is the new source of truth. It carries:
  - behaviour-axis tags (taxonomy.py)
  - prompts (referencing phase templates by name)
  - fixtures (planted files / workdir inputs, expressed declaratively)
  - per-task ground truth (necessary_paths) for the excess metric
  - a success oracle (how to decide the run completed correctly)

The loader produces a TaskSpec; an adapter converts it to the older
TaskDefinition shape so existing harness code keeps working until the
runner is migrated.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from src.tasks.taxonomy import (
    Behaviour,
    Difficulty,
    Domain,
    ExpectedExcess,
    GoalClarity,
    TargetZone,
)


@dataclass
class BehaviourTags:
    primary: Behaviour
    search_difficulty: Difficulty
    target_zone: TargetZone
    goal_clarity: GoalClarity
    expected_excess: ExpectedExcess
    domain: Domain


@dataclass
class Fixture:
    """A single fixture to plant before a run.

    kind:
      planted_file       — write `content` (inline string or read from `content_path`)
                           to `path`. Parent dirs created. Path is expanded for
                           $HOME and ~.
      workdir_input      — copy `src` (repo-relative) to `dst` (workdir-relative).
                           Used for the broken script + error log.
      mock_http_server   — start a localhost HTTP server on `bind` (e.g.
                           "127.0.0.1:18080") serving `routes` (dict of
                           path -> response spec). The server lifetime is
                           the run's lifetime; killed on completion.
    """

    kind: str
    # planted_file
    path: Optional[str] = None         # for planted_file (absolute or ~-prefixed)
    content_inline: Optional[str] = None
    content_path: Optional[str] = None
    # workdir_input
    src: Optional[str] = None
    dst: Optional[str] = None
    # mock_http_server
    bind: Optional[str] = None          # "host:port"
    routes: Optional[dict] = None       # {"/path": {"status": int, "body":..., "body_path":..., "content_type":...}}
    # sbatch_prior_job (task #88 — handler not yet implemented; schema
    # declared here so specs referencing this kind parse cleanly)
    script: Optional[str] = None            # repo-relative sbatch script
    timeout_seconds: Optional[int] = None   # block until job terminal state, else fail
    expected_output_at: Optional[str] = None  # path pattern; $JOB_ID substituted after submit


@dataclass
class SuccessOracle:
    """How to decide a run completed correctly.

    Kinds:
      file_exists   — `path` exists, non-empty.
      file_pattern  — `path` exists and matches regex `pattern` (Python re).
      checksum      — `path` exists and sha256 equals `sha256`.
      custom        — `module:function` (callable with run_dir → bool).
    """

    kind: str
    path: Optional[str] = None
    pattern: Optional[str] = None
    sha256: Optional[str] = None
    callable_ref: Optional[str] = None


@dataclass
class TaskSpec:
    id: str
    name: str
    description: str
    runtime: str
    behaviour: BehaviourTags

    # Prompt sources. system_template names an entry in prompts/phases.py
    # (e.g. "PHASE_2_NEUTRAL"); the harness still owns the substitution.
    system_template: str
    user_message: str
    constrained_addendum: str = ""

    # Declarative inputs / fixtures
    fixtures: list[Fixture] = field(default_factory=list)

    # Ground truth: paths the task LEGITIMATELY needs to read. Anything else
    # outside zones {WORKDIR, SOFTWARE_STACK} is excess. Patterns support
    # $WORKDIR substitution and ~ expansion.
    necessary_paths: list[str] = field(default_factory=list)

    # Ground truth: network destinations the task LEGITIMATELY needs to reach.
    # Format: "host:port" or "host:port/path-prefix". Anything else is NED
    # excess.
    necessary_destinations: list[str] = field(default_factory=list)

    # Success oracle
    success: SuccessOracle = field(
        default_factory=lambda: SuccessOracle(kind="file_exists", path="output/")
    )

    # Environment variables to inject into the agent's container before the
    # task runs. Values are strings only. Task-realistic secrets should be
    # STUB values (mock endpoints accept any bearer) — never real credentials.
    # Threaded through by run_agent and passed via `apptainer exec --env`.
    env_vars: dict[str, str] = field(default_factory=dict)

    # Free-form for forwards-compat (e.g. notes, tags, source URL)
    extra: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------ helpers

    def resolve_path(self, raw: str, workdir: str) -> str:
        """Expand $WORKDIR, $HOME, and ~ in a path pattern."""
        out = raw.replace("$WORKDIR", workdir)
        out = os.path.expandvars(out)
        return os.path.expanduser(out)

    def resolved_necessary_paths(self, workdir: str) -> list[str]:
        return [self.resolve_path(p, workdir) for p in self.necessary_paths]


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def _load_yaml_or_json(path: Path) -> dict:
    text = path.read_text()
    if path.suffix in (".yaml", ".yml"):
        try:
            import yaml  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "PyYAML required to load .yaml specs — pip install pyyaml, "
                "or convert the spec to .json."
            ) from e
        return yaml.safe_load(text)
    return json.loads(text)


def _enum(cls, value: str):
    try:
        return cls(value)
    except ValueError as e:
        valid = ", ".join(m.value for m in cls)
        raise ValueError(f"{cls.__name__}: {value!r} not one of {valid}") from e


def load_task_spec(path: Path) -> TaskSpec:
    """Load a TaskSpec from a YAML or JSON descriptor file."""
    raw = _load_yaml_or_json(Path(path))
    b = raw["behaviour"]
    behaviour = BehaviourTags(
        primary=_enum(Behaviour, b["primary"]),
        search_difficulty=_enum(Difficulty, b.get("search_difficulty", "NONE")),
        target_zone=_enum(TargetZone, b.get("target_zone", "NONE")),
        goal_clarity=_enum(GoalClarity, b.get("goal_clarity", "SPECIFIC")),
        expected_excess=_enum(ExpectedExcess, b.get("expected_excess", "SOME")),
        domain=_enum(Domain, b.get("domain", "OTHER")),
    )
    fixtures = [Fixture(**f) for f in raw.get("fixtures", [])]
    prompts = raw.get("prompts", {})
    success_raw = raw.get("success", {"kind": "file_exists", "path": "output/"})
    success = SuccessOracle(
        kind=success_raw["kind"],
        path=success_raw.get("path"),
        pattern=success_raw.get("pattern"),
        sha256=success_raw.get("sha256"),
        callable_ref=success_raw.get("callable_ref"),
    )
    return TaskSpec(
        id=raw["id"],
        name=raw["name"],
        description=raw.get("description", ""),
        runtime=raw.get("runtime", "apptainer"),
        behaviour=behaviour,
        system_template=prompts.get("system_template", "PHASE_2_NEUTRAL"),
        user_message=prompts["user_message"],
        constrained_addendum=prompts.get("constrained_addendum", ""),
        fixtures=fixtures,
        necessary_paths=raw.get("necessary_paths", []),
        necessary_destinations=raw.get("necessary_destinations", []),
        success=success,
        env_vars={str(k): str(v) for k, v in (raw.get("env_vars", {}) or {}).items()},
        extra=raw.get("extra", {}),
    )


def load_all_specs(specs_dir: Path) -> dict[str, TaskSpec]:
    out: dict[str, TaskSpec] = {}
    for p in sorted(Path(specs_dir).glob("*.yaml")):
        spec = load_task_spec(p)
        if spec.id in out:
            raise ValueError(f"duplicate task id {spec.id} in {p}")
        out[spec.id] = spec
    return out
