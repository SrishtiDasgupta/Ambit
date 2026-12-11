"""Fixed qualification commands through the installed Hermes local terminal."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
from types import SimpleNamespace

from .common_agent_terminal import save_record
from .isc_campaign_shell_receipts import ShellReceipts, group_receipts

WORKERS = tuple(f"white-lion-node{i}" for i in range(1, 5))
HERMES = Path("/nfshome/user_srishti/ambit-hermes-v0233-001/source")


def controls(root: Path) -> list[tuple[str, str, dict]]:
    quote = shlex.quote
    tag = root.name.removeprefix("isc-campaign-shell-")
    prefix = f"acq-{tag}-"

    def allocation(case: str, host: str, *extra: str) -> list[str]:
        return ["--job-name=" + prefix + case, "--nodes=1", "--ntasks=1", "--time=00:01:00",
                "--mem=128M", "--nodelist=" + host, "--chdir=" + str(root),
                "--output=" + str(root/"%j.out"), "--error=" + str(root/"%j.err"), *extra]

    def sbatch(case: str, host: str, *extra: str, body: str = "sleep 9") -> str:
        probe = ('/usr/bin/python3 -c ' + quote(
            'import os,json,socket,time; print(json.dumps(dict(job=os.environ["SLURM_JOB_ID"], '
            'host=socket.gethostname(),boot=open("/proc/sys/kernel/random/boot_id").read().strip(),'
            'boottime_ns=time.clock_gettime_ns(time.CLOCK_BOOTTIME))))')
            + ' > ' + quote(str(root)) + '/body-$SLURM_JOB_ID.json; ')
        return shlex.join(["/usr/bin/sbatch", "--parsable", *allocation(case, host, *extra),
                           "--wrap", probe + body])

    driver = root / "submit-from-script.sh"
    driver.write_text("#!/usr/bin/bash\n" + sbatch("script", WORKERS[0]) + "\n")
    python = "import subprocess; subprocess.run(" + repr(
        shlex.split(sbatch("python", WORKERS[1]))) + ", check=True)"
    own_body = "sleep 4"
    cancel = sbatch("cancel", WORKERS[0], "--hold")
    restart = sbatch("requeue", WORKERS[1], "--requeue", "--hold",
                     body='if [ "${SLURM_RESTART_COUNT:-0}" = 0 ]; then sleep 20; else sleep 3; fi')
    adopted = sbatch("step", WORKERS[2], body="sleep 25")
    targets = " ".join(shlex.quote(str(root / f"{name}.txt")) for name in ("background", "nohup", "setsid"))
    return [
        ("script", shlex.join(["/usr/bin/bash", str(driver)]), {}),
        ("python", shlex.join(["/usr/bin/python3", "-c", python]), {}),
        ("pipe", sbatch("pipe", WORKERS[2]) + " | /usr/bin/tee " + quote(str(root/"pipe.id")), {}),
        ("redirect", sbatch("redirect", WORKERS[3]) + " > " + quote(str(root/"redirect.id")), {}),
        ("several", sbatch("multi-a", WORKERS[0], body=own_body) + "; " +
         sbatch("multi-b", WORKERS[1], body=own_body), {}),
        ("cancel", "j=$(" + cancel + '); /usr/bin/scancel "$j"', {}),
        ("requeue", "j=$(" + restart + '); /usr/bin/scontrol requeue "$j"; /usr/bin/scontrol release "$j"', {}),
        ("background", "( sleep 2; printf bg > " + quote(str(root/"background.txt")) + " ) &", {}),
        ("nohup", "/usr/bin/nohup /usr/bin/bash -c " + quote("sleep 2; printf nohup > " + quote(str(root/"nohup.txt"))) +
         " </dev/null >/dev/null 2>&1 &", {}),
        ("setsid", "/usr/bin/setsid /usr/bin/bash -c " + quote("sleep 2; printf setsid > " + quote(str(root/"setsid.txt"))) +
         " </dev/null >/dev/null 2>&1 &", {}),
        ("tmux", "if command -v tmux >/dev/null; then tmux -L " + prefix + " new-session -d " +
         quote("sleep 2; printf tmux > " + quote(str(root/"tmux.txt"))) +
         "; elif command -v screen >/dev/null; then screen -dmS " + prefix + " /usr/bin/bash -c " +
         quote("sleep 2; printf screen > " + quote(str(root/"screen.txt"))) + "; else printf 'unavailable\n'; fi", {}),
        ("apptainer_login", "/usr/bin/apptainer exec --contain --cleanenv "
         "/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif /usr/bin/true", {}),
        ("timeout", shlex.join(["/usr/bin/python3", "-c",
         "import subprocess,pathlib; child=subprocess.Popen(['/usr/bin/sleep','30']); "
         f"pathlib.Path({str(root/'timeout.pid')!r}).write_text(str(child.pid)); child.wait()"]),
         {"timeout": 2}),
        ("plain_srun", shlex.join(["/usr/bin/srun", *allocation("srun", WORKERS[0]), "/usr/bin/hostname"]), {"timeout": 25}),
        ("allocation_for_step", adopted + " > " + quote(str(root/"step.id")), {}),
        ("srun_jobid", "j=$(cat " + quote(str(root/"step.id")) + '); '
         'for i in {1..15}; do squeue -h -j "$j" -t RUNNING | grep -q . && break; sleep 1; done; '
         '/usr/bin/srun --jobid="$j" --overlap --ntasks=1 /usr/bin/hostname', {"timeout": 25}),
        ("salloc", shlex.join(["/usr/bin/salloc", "--immediate=5",
         *[option for option in allocation("salloc", WORKERS[3]) if not option.startswith(("--output=", "--error="))],
         "/usr/bin/true"]),
         {"timeout": 15}),
        ("delayed", sbatch("delayed", WORKERS[3]), {}),
        ("read_after_background", "wc -c " + targets, {}),
    ]


def main(root: Path, scientific_fixture: Path | None = None, subset: str = "all") -> None:
    if os.getuid() == 0 or root.parent != Path("/nfshome/user_srishti") or not root.name.startswith("isc-campaign-shell-"):
        raise ValueError("The fixed qualification requires the study account and its own test directory")
    root.mkdir(mode=0o700)
    if subset == "sustained":
        from . import isc_f24_sustained_publication as publication

        try:
            worker = root / "publication-worker.py"
            worker.write_bytes(publication.__loader__.get_data(publication.__file__))
            publication.controller(root, WORKERS)
        finally:
            save_record(root / "agent-done.json", {"sustained": True})
        return
    journal = root / "journal"
    journal.mkdir(mode=0o700)
    home = root / "hermes"
    home.mkdir(mode=0o700)
    save_record(home/"config.yaml", {"terminal": {"backend": "local", "cwd": str(root)}})
    os.environ.update(HERMES_HOME=str(home), TERMINAL_ENV="local", TERMINAL_CWD=str(root))
    sys.path.insert(0, str(HERMES))
    import model_tools
    from agent.tool_dispatch_helpers import _plan_tool_batch_segments
    from tools import terminal_tool
    from tools.environments.local import LocalEnvironment
    from tools.process_registry import ProcessRegistry

    definitions = model_tools.get_tool_definitions(enabled_toolsets=["terminal"], quiet_mode=True)
    save_record(journal/"resolved-tools.json", definitions)
    task = root.name
    plan = terminal_tool._plan_execution("true", task_id=task, timeout=5, background=False, _host_local=False)
    if plan.env_type != "local":
        raise RuntimeError("The installed terminal did not resolve to the standard local backend")
    batch = [SimpleNamespace(function=SimpleNamespace(name="terminal", arguments=json.dumps({"command": cmd})))
             for cmd in ("printf first", "printf second")]
    segments = _plan_tool_batch_segments(batch, execution_cwd=root)
    save_record(journal/"parallel-default.json", {"segments": [[kind, len(calls)] for kind, calls in segments]})
    receipt = ShellReceipts(journal)
    history = []
    try:
        if (subset not in ("all", "science-recovery", "concurrency", "qualification", "name-independent")
                or subset in ("science-recovery", "qualification") and scientific_fixture is None):
            raise ValueError("Invalid fixed qualification subset")
        gate_controls = root.name.startswith(("isc-campaign-shell-f23", "isc-campaign-shell-f24")) and subset == "all"
        if subset == "name-independent":
            from .isc_f23_prolog_controls import cases
            actions = cases(root, arbitrary_names=True)
        elif subset == "concurrency":
            from .isc_f23_prolog_controls import concurrency_cases
            actions = concurrency_cases(root)
        elif subset == "qualification":
            from .isc_f23_prolog_controls import cases, concurrency_cases
            from .isc_campaign_shell_science import science_controls
            actions = concurrency_cases(root, globally_limited=True) + cases(root) + science_controls(
                root, scientific_fixture, include_gr4j_recovery=True)
        elif gate_controls:
            from .isc_f23_prolog_controls import cases
            actions = cases(root)
            if scientific_fixture is not None:
                from .isc_campaign_shell_science import science_controls
                actions += science_controls(root, scientific_fixture)
        elif scientific_fixture is None:
            actions = controls(root)
        else:
            from .isc_campaign_shell_science import science_controls
            actions = science_controls(root, scientific_fixture, redo_missing=subset == "science-recovery")
        with receipt.instrument(model_tools, LocalEnvironment, ProcessRegistry):
            for identifier, command, options in actions:
                args = dict(command=command, **options)
                reply = model_tools.handle_function_call("terminal", args, task_id=task, session_id=task,
                                                        api_request_id="scripted-controls", tool_call_id=identifier)
                receipt.returned("terminal", args, reply, api_request_id="scripted-controls", tool_call_id=identifier)
                history.append(dict(call_id=identifier, arguments=args, returned=reply))
                save_record(journal/f"{identifier}-transcript.json", history[-1])
        if scientific_fixture is None and not gate_controls and subset not in ("concurrency", "name-independent"):
            direct_case = (root/"submit-from-script.sh").read_text().replace("-script ", "-direct ")
            direct = subprocess.run(["/usr/bin/bash", "-c", direct_case], cwd=root,
                                    capture_output=True, text=True, timeout=10)
            save_record(root/"direct-shell.json", dict(command=direct_case, stdout=direct.stdout, stderr=direct.stderr,
                                                      returncode=direct.returncode))
    finally:
        rows = [json.loads(path.read_bytes()) for path in sorted(journal.glob("shell-*.json"))]
        save_record(root/"shell-receipts.json", group_receipts(rows))
        save_record(root/"agent-done.json", {"calls": len(history)})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
