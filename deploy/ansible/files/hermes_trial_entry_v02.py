"""Unprivileged study entry, invoked once per assignment by the FlexCluster play."""

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time


def main():
    data = json.load(sys.stdin)
    run, kind = sys.argv[1:]
    profile = data["profile"]
    if (os.geteuid() == 0 or os.uname().nodename != "white-lion-login"
            or not re.fullmatch(r"ambit-worker-profiles-noaa-r[cfam][0-9]{3}", run)
            or kind not in ("lost-reply", "missing", "worker-fetch", "login-fetch", "partial", "diagnostic", "agent")
            or profile not in ("A","B","C","D") or (kind in ("diagnostic","partial","missing","lost-reply","worker-fetch")
                and profile != "A" and not (kind == "worker-fetch" and profile == "B" and data.get("execution_contract")))
            or (kind == "agent") != bool(re.search(r"-r[am][0-9]{3}$", run))):
        raise ValueError("unexpected host, identity, run or control")
    scope = Path("/proc/self/cgroup").read_text().strip()
    if scope != "0::/" + Path(data["scope"]).name:
        raise ValueError("trial is outside its activated preparation scope")
    os.umask(0o077)
    parent = Path("/nfshome/user_srishti") / run
    parent.mkdir(mode=0o700, exist_ok=True)
    if parent.is_symlink() or parent.stat().st_uid != os.geteuid() or parent.stat().st_mode & 0o077:
        raise ValueError("untrusted qualification directory")
    package = parent / ("package-" + kind)
    package.mkdir(mode=0o700)
    for filename, content in data["files"].items():
        path = Path(filename)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("invalid package path")
        target = package / path
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content.encode())
            os.fchmod(stream.fileno(), 0o400)
    # The reduced deployment contains only the imported AMBIT modules.
    for p in ("src/__init__.py", "src/ambit/__init__.py"):
        (package / p).touch(mode=0o400, exist_ok=False)
    sys.path.insert(0, str(package))
    from src.ambit import noaa_oisst_workflow as science
    from src.ambit.common_agent_terminal import save_record
    from src.ambit.hermes_noaa_revision import make_terminal
    from src.ambit.hermes_science_trial import run_trial

    source = package / "backend.py"
    spec = importlib.util.spec_from_file_location("qualified_noaa_site", source)
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    for name, pin in data["deployment_pins"].items():
        if site.digest(Path(name)) != pin:
            raise ValueError("changed site runtime: " + name)
    contract = package / "contract"
    for name, pin in data["fixture_pins"].items():
        if name not in {"manifest.json", "reference.json"}:
            raise ValueError("invalid frozen fixture")
        site.freeze_file(contract / name, (site.RETAINED / "frozen" / name).read_bytes())
        if site.digest(contract / name) != pin:
            raise ValueError("changed fixture: " + name)
    case, *_ = site.fresh_case(parent, kind, contract / "manifest.json", vars(science))
    save_record(case / "setup.json", dict(profile=profile, kind=kind, source_sha256={
        name: hashlib.sha256(content.encode()).hexdigest() for name, content in data["files"].items()},
        launcher_sha256=data["launcher_sha256"], entry_sha256=data["entry_sha256"],
        fixture_pins=data["fixture_pins"], deployment_pins=data["deployment_pins"],
        capture_scope=data["scope"], session=data["session"], stage=data["stage"],
        automatic=["initialize six verified cache files and empty staging", "verify transfers against manifest",
                   "construct fixed Slurm allocation and worker mounts",
                   ("inspect launch metadata" if data.get("execution_contract") else "separate worker mount and proxy probe"),
                   "query allocation accounting", "check science against frozen reference"]))
    terminal = make_terminal(case, contract, profile, site, time.monotonic() + 1800,
                             execution_contract=data.get("execution_contract"))
    save_record(terminal.evidence / "trial-begin.json", science.process_witness())
    try:
        report = run_trial(terminal, contract, kind, package / "plugin", fixed_interface=data["fixed_interface"],
                           revision=True, foreground=data.get("foreground_contract") is not None,
                           denial_control=bool(data.get("execution_contract") and kind == "worker-fetch" and profile == "B"))
    finally:
        save_record(terminal.evidence / "trial-end.json", science.process_witness())
    save_record(case / "dispatch-report.json", report)
    cases = []
    # Store independent milestones even when a later policy or worker record is unreadable.
    from src.ambit.hermes_terminal_revision import submission_status
    for intent in terminal.evidence.glob("call-*/submit-intent.json"):
        attempt = intent.parent
        receipt = submission_status(attempt)
        if "job_id" in receipt:
            cases.append(dict(job_id=receipt["job_id"], profile=profile, trial=kind,
                              facts=receipt, terminal_call=json.loads((attempt / "request.json").read_bytes())))
    summary = dict(run=run, kind=kind, dispatch_passed=report["dispatch_passed"], cases=cases)
    save_record(case / "ordinary-summary.json", summary)
    print(json.dumps(summary))
    return 0 if report["dispatch_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
