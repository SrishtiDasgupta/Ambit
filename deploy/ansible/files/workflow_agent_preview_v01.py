"""Resolve each profile's public terminal on the installed White Lion runtime."""

import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time


raw = sys.stdin.buffer.read()
payload = json.loads(raw)
if sha256(raw).hexdigest() != sys.argv[1]:
    raise ValueError("preview payload changed in transit")
if os.geteuid() == 0 or os.uname().nodename != "white-lion-login":
    raise ValueError("workflow preview requires the unprivileged White Lion login runtime")

with TemporaryDirectory(prefix="ambit-workflow-preview-") as scratch:
    root = Path(scratch)
    package = root / "package"
    for relative, source in payload["files"].items():
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("invalid preview file")
        target = package / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)
    sys.path.insert(0, str(package))
    from src.ambit.workflow_agent import check_public_assignment, scoped_agent_type, scoped_context, verify_system_context
    from src.ambit.hermes_science_trial import _runtime_provenance
    from src.ambit.hermes_foreground_contract import VERSION, argument_error, effective_tools
    from src.ambit.hermes_trial_binding import HermesBinding

    runtime = _runtime_provenance()
    expected = payload["interface"]
    def digest(value):
        return sha256((json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True) + "\n").encode()).hexdigest()
    os.environ.update(HERMES_HOME=str(root / "hermes"), TERMINAL_ENV="local", TERMINAL_CWD="/work",
                      TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
    import model_tools
    tools = [t for t in model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
             if t["function"]["name"] == "terminal"]
    if [digest(runtime)] != expected["runtime"] or [digest(tools)] != expected["tools"]:
        raise ValueError("installed runtime or terminal schema differs from the fixed qualification")
    boundary = [{"command":"ls","timeout":n,"workdir":"/work"} for n in (0,1,600,601,120000)]
    boundary.extend(({"command":"ls","workdir":"/"}, {"command":"ls"}))
    accepted = [HermesBinding.supported(args) for args in boundary]
    if accepted != [False,True,True,False,False,False,True] or accepted != [argument_error(a) is None for a in boundary]:
        raise ValueError("foreground schema and installed binding disagree")
    workflow = payload["workflow"]
    inputs = payload["input"]
    revision = payload.get("adapter_revision")
    placements = {}
    for profile in "ABCD":
        workspace = root / profile
        deadline = time.monotonic() + 1800
        if workflow == "heat":
            from src.ambit.hermes_heat_revision import heat_terminal, heat_prompt
            seed = base64.b64decode(inputs["payload"], validate=True)
            (workspace / "project").mkdir(parents=True)
            (workspace / "stage").mkdir()
            (workspace / "journal").mkdir()
            (workspace / "project/seed.petsc").write_bytes(seed)
            terminal = heat_terminal(workspace, profile, inputs["sha256"], None, deadline)
            prompt = heat_prompt(terminal, final_grid=bool(revision))
        elif workflow == "trajectory":
            from src.ambit.trajectory_controls import trajectory_terminal, task_prompt
            from src.ambit.trajectory_site import initialize
            initialize(workspace, inputs["payload"])
            terminal = trajectory_terminal(workspace, profile, inputs["sha256"], None, deadline)
            prompt = task_prompt(profile, terminal.inventory)
        elif workflow == "ensemble":
            from src.ambit.ensemble_controls import EnsembleTerminal, prompt_for
            from src.ambit.ensemble_site import initialize
            initialize(workspace, base64.b64decode(inputs["payload"], validate=True))
            extra = {}
            if "archive_snapshot" in payload:
                from src.ambit.ensemble_controls import ARCHIVE_ADAPTER
                if revision != ARCHIVE_ADAPTER:
                    raise ValueError("archive snapshot lacks its adapter revision")
                extra.update(archive_input=True, site_owns_access=True)
            terminal = EnsembleTerminal(workspace, profile, inputs["sha256"], None, deadline,
                                        checked_prepare=bool(revision), **extra)
            prompt = prompt_for(terminal)
        else:
            raise ValueError("unknown workflow")
        assigned = payload["profiles"][profile]
        check_public_assignment(terminal, assigned, prompt)
        placements[profile] = dict(prompt_sha256=sha256(prompt.encode()).hexdigest(),
                                   inventory_sha256=digest(terminal.inventory))
        if revision:
            from src.ambit.hermes_foreground_contract import bind_foreground_contract
            binding = HermesBinding(terminal)
            bind_foreground_contract(binding, tools)
            command = ("ambit-prepare probe -- heat 129 zero" if workflow == "heat" else
                       "ambit-prepare probe -- ensemble /job-inputs/USW00014739.dly m2 m4")
            for key, sample, status in ([('bad', command.replace('/job-inputs/', '/stage/'), 1)]
                                        if workflow == 'ensemble' else []) + [('valid', command, 0)]:
                arguments = {"command": sample, "timeout": 60}
                binding.pending = {key: arguments}
                if binding.guard("terminal", arguments) is not None:
                    raise ValueError("fixed command check refused by the provider guard")
                observed = binding.execute(sample, 60, cwd="/work")
                if observed["returncode"] != status:
                    raise ValueError("documented operand check disagrees with installed backend")
            placements[profile]["command_probe"] = dict(command=command, exit_code=observed["returncode"])
            if "archive_snapshot" in payload:
                from src.ambit.ensemble_controls import DIRECT, STAGED
                from src.ambit.ensemble_science import OBJECT
                operands = [DIRECT, STAGED, OBJECT]
                for ordinal, source in enumerate(operands, 1):
                    key = f"source-{ordinal}"
                    sample = f"ambit-prepare g{ordinal} -- ensemble {source} m4 m2"
                    arguments = {"command": sample, "timeout": 60}
                    binding.pending = {key: arguments}
                    if binding.guard("terminal", arguments) is not None:
                        raise ValueError("provider guard refused a documented GR4J operand")
                    if binding.execute(sample, 60, cwd="/work")["returncode"]:
                        raise ValueError("backend refused a documented GR4J operand")
                placements[profile]["prepared_sources"] = operands
    from run_agent import AIAgent

    context = scoped_context()
    agent_type = scoped_agent_type(AIAgent, context)
    system_message = agent_type.__new__(agent_type)._build_system_prompt()
    verify_system_context(context, [{"role": "system", "content": system_message}])
    print(json.dumps(dict(workflow=workflow, profiles=placements, runtime_sha256=digest(runtime), scoped_context=context,
                          tools_sha256=digest(tools), foreground_contract=VERSION,
                          effective_tools_sha256=digest(effective_tools(tools)), argument_boundary=accepted,
                          adapter_revision=revision, provider_requests=0, submissions=0, observer_activations=0)))
