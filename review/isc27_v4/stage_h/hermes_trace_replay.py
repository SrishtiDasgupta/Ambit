"""Replay the E902 dispatches through the pinned site terminal and Hermes when installed."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replay(root, manifest, forcing, plugin=None):
    from src.ambit.ensemble_controls import EnsembleTerminal
    from src.ambit.hermes_trial_binding import bind

    if digest(forcing) != manifest["forcing_sha256"]:
        raise ValueError("the E902 project file differs")
    root.mkdir(mode=0o700)
    for name in ("project", "stage", "output", "journal"):
        (root/name).mkdir(mode=0o700)
    shutil.copyfile(forcing, root/"project/USW00014739.dly")
    (root/"stage/stage-marker").write_bytes(b"job-staged\n")

    def unexpected_submission(*_args):
        raise AssertionError("an E902 replay dispatch cannot submit a job")

    terminal = EnsembleTerminal(root, manifest["profile"], manifest["forcing_sha256"], unexpected_submission,
                                time.monotonic()+1800, checked_prepare=True)
    binding = bind(terminal)
    if plugin is not None:
        from src.ambit.hermes_science_trial import _runtime_provenance
        expected = manifest["runtime"]
        sys.path.insert(0,str(Path(expected["executable"]).parents[2]))
        runtime = _runtime_provenance()
        for field in ("commit","executable","file_sha256","python","distributions"):
            if runtime[field] != expected[field]:
                raise ValueError(f"installed Hermes differs in {field}")
        home = root/"hermes"
        shutil.copytree(plugin, home/"plugins/ambit-terminal")
        (home/"config.yaml").write_text(json.dumps(manifest["config"],sort_keys=True))
        os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="ambit-trial", TERMINAL_CWD="/work",
                          TERMINAL_TIMEOUT="420", TERMINAL_MAX_FOREGROUND_TIMEOUT="600")
        import model_tools
        from tools import terminal_tool
        definitions = [item for item in model_tools.get_tool_definitions(enabled_toolsets=["terminal"],
                        quiet_mode=True) if item["function"]["name"] == "terminal"]
        if definitions != manifest["resolved_tools"]:
            raise ValueError("installed Hermes resolved a different terminal interface")
        session = root.name
        check = terminal_tool._plan_execution("ls /project", task_id=session, timeout=420,
                                              background=False, _host_local=False)
        if check.env_type != "ambit-trial" or terminal_tool._acquire_env(check, session) is not binding:
            raise ValueError("the pinned AMBIT backend is not active")
        binding.schema = definitions

        def invoke(args):
            return json.loads(model_tools.handle_function_call("terminal", args, task_id=session))

    else:
        def invoke(args):
            result = binding.execute(**args, cwd="/work")
            return dict(exit_code=result["returncode"], output=result["output"], error=None)

    observations = []
    for entry in manifest["ordered_trace"]:
        args = entry["args"]
        binding.pending = {entry["call_id"]:args}
        begin = time.monotonic_ns()
        if not observations:
            started = begin
        outcome = invoke(args)
        end = time.monotonic_ns()
        observations.append(dict(sequence=entry["sequence"], call_id=entry["call_id"],
                                 returned=outcome, dispatch_to_return_ns=end-begin))
    elapsed = end-started
    for original, observed in zip(manifest["ordered_trace"], observations):
        if observed["returned"] != original["expected_rendered"]:
            raise ValueError(f"replay outcome differs at call {original['sequence']}")
    if list((root/"journal").glob("call-*/submit-intent.json")):
        raise ValueError("unexpected submission intent")
    receipt = dict(layer="installed-hermes" if plugin is not None else "offline-site-backend",
                   expected_statuses_match=True, total_ns=elapsed, calls=observations,
                   jobs=0, provider_requests=0)
    (root/"trace-result.json").write_text(json.dumps(receipt,indent=2,sort_keys=True)+"\n")
    return receipt


if __name__ == "__main__":
    root, manifest, forcing = map(Path, sys.argv[1:4])
    plugin = Path(sys.argv[4]) if len(sys.argv)==5 else None
    if plugin is not None:
        sys.path.insert(0,str(Path(__file__).resolve().with_name("runtime.pyz")))
    replay(root, json.loads(manifest.read_bytes()), forcing, plugin)
