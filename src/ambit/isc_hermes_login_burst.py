"""Login-only fixed dispatch timing through the pinned Hermes AMBIT backend."""
from __future__ import annotations

from collections import defaultdict
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import statistics
import subprocess
import sys
import time

ORDER = ("off", "default", "default", "off")
CATEGORIES = ("ls", "cat", "grep", "python3", "squeue", "write")


def select_burst_runtime(artifacts: dict, predecessor_sha256: str, candidate: dict | None) -> str:
    if candidate is None:
        return artifacts["runtime.pyz"]
    if candidate["version"] != "F2.1" or candidate["predecessor_sha256"] != predecessor_sha256:
        raise ValueError("the candidate does not bind to the frozen F2 predecessor")
    if candidate["unchanged_observer_sha256"] != artifacts["observer.so"]:
        raise ValueError("the candidate observer differs from the native baseline")
    return candidate["runtime_sha256"]


def commands(count: int) -> list[tuple[str, str, list[str]]]:
    """Pair a literal Hermes call with a fixed argv allowlist, without a shell."""
    rows = []
    for index in range(count):
        category = CATEGORIES[index % len(CATEGORIES)]
        name = f"sample-{index:04d}.txt"
        args = {
            "ls": ["ls", "-1", name],
            "cat": ["cat", name],
            "grep": ["grep", "-F", "AMBIT", name],
            "python3": ["python3", "-c", f"print({index} + 1)"],
            "squeue": ["squeue", "--noheader", "--name", f"ambit-login-burst-{index:04d}"],
            "write": ["python3", "-c", f"from pathlib import Path; Path('out-{index:04d}').write_text('AMBIT\\n')"],
        }[category]
        rows.append((category, shlex.join(args), [f"/usr/bin/{args[0]}", *args[1:]]))
    return rows


def block_deltas(arms: list[dict]) -> dict[str, list[float]]:
    groups = defaultdict(list)
    result = {key: [] for key in ("end_to_end", *CATEGORIES)}
    for arm in arms:
        groups[arm["block"]].append(arm)
    for group in groups.values():
        group.sort(key=lambda arm: arm["position"])
        if tuple(arm["mode"] for arm in group) != ORDER or any("error" in arm for arm in group):
            continue
        def latency(arm, key):
            if key == "end_to_end":
                return arm["total_ns"]
            values = [call["latency_ns"] for call in arm["calls"] if call["category"] == key]
            return statistics.mean(values) if values else None
        for key in result:
            values = [latency(arm, key) for arm in group]
            if any(value is None for value in values):
                continue
            off = statistics.mean((values[0], values[3]))
            on = statistics.mean((values[1], values[2]))
            if off > 0:
                result[key].append(round(100 * (on / off - 1), 12))
    return result


def summarize(arms: list[dict]) -> dict:
    by_category = {}
    for category, values in block_deltas(arms).items():
        row = dict(block_slowdown_pct=values, mean_pct=statistics.mean(values) if values else None)
        if len(values) == 6:
            # Student t, five degrees of freedom, with block as the sampling unit.
            se = statistics.stdev(values) / math.sqrt(6)
            mean = row["mean_pct"]
            row.update(ci95_pct=[mean - 2.570582 * se, mean + 2.570582 * se],
                       one_sided_upper95_pct=mean + 2.015048 * se)
        by_category[category] = row
    return by_category


def dispatch(root: Path, manifest_file: Path, plugin: Path, count: int) -> None:
    sys.path.insert(0, str(manifest_file.with_name("runtime.pyz")))
    from src.ambit.common_agent_terminal import TrialTerminal
    from src.ambit.hermes_science_trial import _runtime_provenance
    from src.ambit.hermes_trial_binding import bind

    manifest = json.loads(manifest_file.read_bytes())
    sys.path.insert(0, str(Path(manifest["runtime"]["executable"]).parents[2]))
    runtime = _runtime_provenance()
    control = manifest["runtime"]
    if runtime != control:
        differences = {key: {"expected": control.get(key), "actual": val} for key, val in runtime.items()
                       if control.get(key) != val}
        (root / "failure.json").write_text(json.dumps({"runtime_differences": differences}))
        raise ValueError("Hermes runtime differs from its pinned provenance")
    for folder in ("project", "work", "journal"):
        (root / folder).mkdir()
    work = root / "work"
    planned = commands(count)
    for index, (category, _, _) in enumerate(planned):
        if category in ("ls", "cat", "grep"):
            (work / f"sample-{index:04d}.txt").write_text("AMBIT fixed command input\n")

    class FixtureTerminal(TrialTerminal):
        def _execute(self, argv: list[str], directory: Path, deadline: float) -> dict:
            selected = allowlist.get(tuple(argv))
            if selected is None:
                raise ValueError("command is outside the fixed login timing fixture")
            proc = subprocess.run(selected, cwd=work, capture_output=True, text=True,
                                  env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                                  timeout=max(0.001, deadline - time.monotonic()))
            return {"exit_code": proc.returncode, "output": proc.stdout + proc.stderr}

    def reject_submission(*_args):
        raise AssertionError("login latency fixture cannot submit a job")

    allowlist = {tuple(shlex.split(command)): argv for _, command, argv in planned}
    terminal = FixtureTerminal(root / "project", work, root / "journal", (), manifest["profile"],
                               "login-burst", reject_submission, deadline=time.monotonic() + 1800)
    binding = bind(terminal)
    home = root / "hermes"
    shutil.copytree(plugin, home / "plugins/ambit-terminal")
    (home / "config.yaml").write_text(json.dumps(manifest["config"]))
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    import model_tools
    from tools import terminal_tool
    tools = [item for item in model_tools.get_tool_definitions(enabled_toolsets=["terminal"],
             quiet_mode=True) if item["function"]["name"] == "terminal"]
    if tools != manifest["resolved_tools"]:
        raise ValueError("Hermes resolved a different terminal interface")
    binding.schema = tools
    session = root.parent.name
    plan = terminal_tool._plan_execution(planned[0][1], task_id=session, timeout=30, background=False, _host_local=False)
    if plan.env_type != "ambit-trial" or terminal_tool._acquire_env(plan, session) is not binding:
        raise ValueError("the pinned AMBIT backend is not active")
    calls = []
    started = time.monotonic_ns()
    for index, (category, command, _) in enumerate(planned):
        identifier = f"fixed-{index:04d}"
        args = {"command": command, "timeout": 30}
        binding.pending = {identifier: args}
        began = time.monotonic_ns()
        returned = json.loads(model_tools.handle_function_call("terminal", args, task_id=session))
        ended = time.monotonic_ns()
        calls.append(dict(index=index, category=category, latency_ns=ended - began, exit_code=returned.get("exit_code")))
        if returned.get("exit_code") != 0 or binding.pending:
            (root / "failure.json").write_text(json.dumps(dict(call=calls[-1], returned=returned)))
            raise ValueError(f"{identifier} failed through Hermes")
    result = dict(total_ns=ended - started, calls=calls, runtime_commit=manifest["runtime"]["commit"])
    (root / "result.json").write_text(json.dumps(result) + "\n")


if __name__ == "__main__":
    dispatch(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), int(sys.argv[4]))
