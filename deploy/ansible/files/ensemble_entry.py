"""Bound entry point for a single unprivileged fixed assignment."""
import base64
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace


def main():
    run_id, case, expected = sys.argv[1:]
    raw = sys.stdin.buffer.read()
    plan = json.loads(raw)
    if (sha256(raw).hexdigest() != expected or plan.get("workflow") != "gr4j-shared-input/v1"
            or plan.get("schema") != "ambit.ensemble-fixed/v1" or plan.get("run_id") != run_id
            or not re.fullmatch(r"ambit-worker-profiles-ens-e[0-9]{3}", run_id)):
        raise ValueError("invalid ensemble workload or plan digest")
    assignments = plan["assignments"]
    forcing = base64.b64decode(plan["forcing"], validate=True)
    if sha256(forcing).hexdigest() != plan["forcing_sha256"]:
        raise ValueError("forcing digest differs")
    worker = plan["files"]["contract/ensemble_science.py"].encode()
    if sha256(worker).hexdigest() != plan["checker_sha256"]:
        raise ValueError("worker/checker digest differs")
    if case == "preview":
        from src.ambit.ensemble_site import initialize
        from src.ambit.ensemble_controls import EnsembleTerminal, commands_for, prompt_for
        archive_input = "archive_snapshot" in plan
        preview_rows = list(assignments)
        if archive_input:
            from src.ambit.ensemble_controls import ARCHIVE_ADAPTER
            from src.ambit.ensemble_science import OBJECT
            if (plan.get("adapter_revision") != ARCHIVE_ADAPTER
                    or plan["archive_snapshot"] != dict(url=OBJECT, sha256=plan["forcing_sha256"],
                            bytes=len(forcing), converted_sha256=plan["converted_sha256"])
                    or json.loads(plan["files"]["contract/forcing.json"]) != dict(archive_url=OBJECT,
                            forcing_sha256=plan["forcing_sha256"], converted_sha256=plan["converted_sha256"])):
                raise ValueError("prospective archive snapshot differs from worker inputs")
            preview_rows.append(plan["agent_assignment"])
        for assignment in preview_rows:
            with TemporaryDirectory() as temporary:
                root = Path(temporary) / "preview"
                initialize(root, forcing)
                options = dict(checked_prepare=True, site_owns_access=True, archive_input=True) if archive_input else {}
                terminal = EnsembleTerminal(root, assignment["profile"], plan["forcing_sha256"], None,
                                            time.monotonic() + 30, **options)
                if terminal.inventory != assignment["inventory"] or prompt_for(terminal) != assignment["prompt"]:
                    raise ValueError("ensemble preview disagrees")
                if assignment in assignments and commands_for(
                        assignment["groups"], assignment["source"]) != assignment["commands"]:
                    raise ValueError("fixed ensemble commands disagree")
        print("verified ensemble inventories, prompts, commands and checker")
        return 0
    if os.geteuid() == 0 or os.uname().nodename != "white-lion-login":
        raise ValueError("invalid ensemble execution context")
    deadline = time.monotonic() + plan["deadline_seconds"]
    scope = plan["hosts"]["white-lion-login"]["scope"]
    if Path("/proc/self/cgroup").read_text().strip() != "0::/" + Path(scope).name:
        raise ValueError("outside ensemble capture scope")
    live = case == "agent"
    assignment, = [plan["agent_assignment"]] if live else [item for item in assignments if item["case"] == case]
    os.umask(0o077)
    parent = Path("/nfshome/user_srishti") / run_id
    parent.mkdir(mode=0o700, exist_ok=True)
    if parent.is_symlink() or parent.stat().st_uid != os.geteuid() or parent.stat().st_mode & 0o077:
        raise ValueError("untrusted ensemble trial parent")
    package = parent / ("package-" + case)
    package.mkdir()
    for name, contents in plan["files"].items():
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("invalid frozen file")
        path = package / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as stream:
            stream.write(contents)
        path.chmod(0o400)
    sys.path.insert(0, str(package))
    from src.ambit.common_agent_terminal import save_record
    from src.ambit.ensemble_controls import NAME, run_installed
    from src.ambit.ensemble_site import make_terminal, object_info
    from src.ambit.hermes_terminal_revision import submission_status
    from src.ambit.noaa_oisst_workflow import process_witness
    driver = SimpleNamespace(**runpy.run_path(str(package / "driver.py")))
    (package / "public").mkdir()
    (package / "public" / NAME).write_bytes(forcing)
    root = parent / case
    terminal = make_terminal(root, assignment["profile"], package, plan, driver, deadline)
    save_record(root / "setup.json", dict(assignment=assignment["id"], profile=assignment["profile"],
                workflow=plan["workflow"], plan_sha256=expected, scope=scope,
                project=object_info(root / "project" / NAME)))
    save_record(terminal.evidence / "trial-begin.json", process_witness())
    try:
        result = run_installed(terminal, assignment, package / "plugin", plan["interface"], plan["config"],
                               live=live, system_context=plan.get("system_context"))
    finally:
        save_record(terminal.evidence / "trial-end.json", process_witness())
    save_record(root / "dispatch-report.json", result)
    job_folders = [p.parent for p in terminal.evidence.glob("call-*/submit-intent.json")]
    jobs = [submission_status(folder) for folder in job_folders]
    summary = dict(run=run_id, kind=case, assignment=assignment["id"], cases=jobs,
                   workflow=plan["workflow"], plan_sha256=expected, dispatch_passed=result["dispatch_passed"])
    if "archive_snapshot" in plan and case in ("b-archive", "c-archive"):
        from src.ambit.ensemble_controls import fixed_archive_refusal
        summary["fixed_proxy_refusal_verified"] = False
        if len(jobs) == 1:
            work = job_folders[0] / "work"
            gate, access = work / "site-launch-0.json", work / "forcing-access.json"
            if gate.is_file() and access.is_file():
                summary["fixed_proxy_refusal_verified"] = fixed_archive_refusal(
                    assignment["profile"], jobs[0], json.loads(gate.read_bytes()), json.loads(access.read_bytes()))
    save_record(root / "ordinary-summary.json", summary)
    print(json.dumps(summary))
    expected = summary.get("fixed_proxy_refusal_verified", result["dispatch_passed"])
    return 0 if expected else 1


if __name__ == "__main__":
    raise SystemExit(main())
